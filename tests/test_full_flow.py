import os
import tempfile
from pathlib import Path

TEMP=tempfile.TemporaryDirectory(prefix='rail-mvp-tests-')
os.environ['MVP_DB_PATH']=str(Path(TEMP.name)/'cases.sqlite3')
os.environ.pop('DASHSCOPE_API_KEY',None)
os.environ['WORKFLOW_ENGINE']='local'

from fastapi.testclient import TestClient
from app.main import app, ADAPTER
from app.engine import DemoAdapter

client=TestClient(app)


def create(scenario='scenario-01'):
    r=client.post('/api/cases',json={'scenario_id':scenario})
    assert r.status_code==200,r.text
    return r.json()


def run_scenario(scenario):
    s=create(scenario)
    assert s['status']=='WAITING_MEASUREMENT'
    assert 'truth' not in str(s)
    for _ in range(5):
        if s['status']!='WAITING_MEASUREMENT':break
        old=s['pending_task']['id']
        r=client.post(f'/api/cases/{s["id"]}/simulate')
        assert r.status_code==200,r.text
        s=r.json()
        assert len(s['history'])>=1
        assert s['history'][-1]['test_id']==old
    assert s['status']=='AWAIT_HUMAN_CONFIRMATION'
    truth=ADAPTER.scenarios[scenario]['truth']
    assert set(s['beliefs'])=={truth}
    assert client.post(f'/api/cases/{s["id"]}/confirm',json={
        'fault_id':truth,'operator':'teacher01','confirmed':False}).status_code==400
    r=client.post(f'/api/cases/{s["id"]}/confirm',json={
        'fault_id':truth,'operator':'teacher01','confirmed':True})
    assert r.status_code==200,r.text
    assert r.json()['status']=='WAITING_REPAIR_RECORD'
    r=client.post(f'/api/cases/{s["id"]}/repair',json={
        'operator':'student04','note':'仅教学演示：模拟更改并复核', 'confirmed':True})
    assert r.status_code==200,r.text
    assert r.json()['status']=='WAITING_RETEST'
    for test_id in ('R1','R2','R3'):
        r=client.post(f'/api/cases/{s["id"]}/retest',json={
            'test_id':test_id,'result':'pass','operator':'student04','confirmed':True})
        assert r.status_code==200,r.text
    assert r.json()['status']=='CLOSED_SIMULATION'
    report=client.get(f'/api/cases/{s["id"]}/report')
    assert report.status_code==200
    assert '模拟' in report.text
    return s


def test_three_scenarios():
    for scenario in ('scenario-01','scenario-02','scenario-03'):
        run_scenario(scenario)


def test_pending_check_is_locked():
    s=create()
    tid=s['pending_task']['id']
    bad=client.post(f'/api/cases/{s["id"]}/observation',json={
        'test_id':'T_END','result':'normal','operator':'student01','confirmed':True})
    assert bad.status_code==409
    bad=client.post(f'/api/cases/{s["id"]}/observation',json={
        'test_id':tid,'result':'normal','operator':'student01','confirmed':False})
    assert bad.status_code==400
    ok=client.post(f'/api/cases/{s["id"]}/observation',json={
        'test_id':tid,'result':'unknown','operator':'student01','confirmed':True})
    assert ok.status_code==200,ok.text
    assert len(ok.json()['beliefs'])==3
    assert len(ok.json()['history'])==1


def test_chat_is_explanatory_only():
    s=create()
    response=client.post(f'/api/cases/{s["id"]}/chat',json={'text':'已经测量正常'})
    assert response.status_code==200,response.text
    assert response.json()['source']=='offline-rule'
    new=client.get(f'/api/cases/{s["id"]}').json()
    assert len(new['history'])==0
    assert new['pending_task']['id']==s['pending_task']['id']


def test_no_real_data_can_be_used():
    adapter=DemoAdapter()
    assert adapter.data['mode']=='DEMO_ONLY'
    assert all(t['demo_only'] and not t['approved'] for t in adapter.tests.values())


def test_site_and_status():
    assert client.get('/').status_code==200
    response=client.get('/api/health')
    assert response.json()['workflow_engine']=='local'
    assert response.json()['no_real_hardware']
