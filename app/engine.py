"""完全离线可运行的诊断引擎与可替换适配接口。无真实设备控制。"""
from __future__ import annotations
import json
import math
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / 'data' / 'demo_knowledge.json'


class KnowledgeError(Exception):
    pass


class DemoAdapter:
    def __init__(self, path: Path = DATA_FILE):
        self.data = json.loads(Path(path).read_text(encoding='utf-8'))
        if self.data.get('mode') != 'DEMO_ONLY':
            raise KnowledgeError('MVP仅允许DEMO_ONLY的知识文件')
        self.faults = {x['id']: x for x in self.data['faults']}
        self.tests = {x['id']: x for x in self.data['tests']}
        self.predictions = self.data['predictions']
        self.scenarios = {x['id']: x for x in self.data['scenarios']}
        self.retests = {x['id']: x for x in self.data['retests']}
        for tid, card in self.tests.items():
            if not card.get('demo_only') or card.get('approved'):
                raise KnowledgeError(f'演示测试{tid}不满足模拟环境硬约束')
        for fid in self.faults:
            for tid in self.tests:
                if self.predictions.get(fid, {}).get(tid) not in ('normal','abnormal'):
                    raise KnowledgeError(f'缺失或非法预测：{fid}/{tid}')

    def initial_beliefs(self):
        ids = list(self.faults)
        return {fid: 1 / len(ids) for fid in ids}

    def rank(self, beliefs: dict, used: list[str]):
        """确定性预测信息增益+成本。demo_only为硬过滤；成本是虚构单位。"""
        h0 = entropy(beliefs)
        ranked = []
        for tid, card in self.tests.items():
            if tid in used:
                continue
            partitions = {}
            for fid, weight in beliefs.items():
                outcome = self.predictions[fid][tid]
                partitions.setdefault(outcome, {})[fid] = weight
            posterior_entropy = 0.0
            for group in partitions.values():
                probability = sum(group.values())
                posterior_entropy += probability * entropy({f:p/probability for f,p in group.items()})
            ig = max(0.0, h0 - posterior_entropy)
            cost = card['duration_min']
            utility = ig / (1 + 0.15 * cost)
            ranked.append({'test_id':tid,'name':card['name'],
                           'information_gain':round(ig,5),
                           'cost':cost,'utility':round(utility,5),
                           'eligible':ig > 1e-8})
        ranked.sort(key=lambda x:(-x['utility'],x['test_id']))
        return ranked

    def next_test(self, beliefs, used):
        ranked = self.rank(beliefs,used)
        for row in ranked:
            if row['eligible']:
                return {'id':row['test_id'],**self.tests[row['test_id']],
                        'information_gain':row['information_gain'],
                        'utility':row['utility'],
                        'selection_reason':'对剩余候选故障有较高区分力；模拟测试无需真实测量。'}
        return None

    def update_beliefs(self, beliefs: dict, test_id: str, result: str):
        if result == 'unknown':
            return beliefs.copy(), None
        remaining = {fid:p for fid,p in beliefs.items()
                     if self.predictions[fid][test_id] == result}
        if not remaining:
            return beliefs.copy(), '证据与全部已知故障预测矛盾：请人工核查，不得强行定位。'
        total = sum(remaining.values())
        return {fid:p/total for fid,p in remaining.items()}, None

    def simulate_measurement(self, scenario_id, test_id):
        if scenario_id not in self.scenarios or test_id not in self.tests:
            raise ValueError('无效模拟场景/检查任务')
        truth = self.scenarios[scenario_id]['truth']
        return self.predictions[truth][test_id]

    def report_facts(self, text: str):
        """最小本地知识检索替身；未来换RAG服务。"""
        f = self.data['approved_facts']
        tokens = ['2DQJ','FBJ','DBJ','反位','定位','功率','接点','电路']
        matched = [x for x in f if any(s in text and s in x['content'] for s in tokens)]
        if not matched:
            matched = f
        return matched[:3]


def entropy(weights):
    return -sum(p * math.log2(p) for p in weights.values() if p > 0)


def new_case(adapter, case_id, scenario_id):
    if scenario_id not in adapter.scenarios:
        raise ValueError('未知模拟案例')
    beliefs = adapter.initial_beliefs()
    pending = adapter.next_test(beliefs,[])
    return {'id':case_id,'scenario_id':scenario_id,'symptom':adapter.data['symptom'],
            'mode':'DEMO_ONLY','status':'WAITING_MEASUREMENT', 'beliefs':beliefs,
            'used_tests':[],'pending_task':pending,'ranking':adapter.rank(beliefs,[]),
            'history':[],'round':1,'confirmed_fault':None,'repair_record':None,
            'retest_results':{},'messages':[], 'created_at':None}


def apply_observation(adapter, state, test_id, result, operator='student', source='manual'):
    if state['status'] != 'WAITING_MEASUREMENT':
        raise ValueError('当前状态不允许提交测量结果')
    if state['pending_task']['id'] != test_id:
        raise ValueError('提交检查项与当前待测任务不一致')
    if result not in ('normal','abnormal','unknown'):
        raise ValueError('结果必须为normal/abnormal/unknown')
    before = state['beliefs'].copy()
    after, conflict = adapter.update_beliefs(before,test_id,result)
    state['used_tests'].append(test_id)
    state['beliefs'] = after
    event = {'round':state['round'],'test_id':test_id, 'result':result,
             'operator':operator, 'source':source, 'before':before, 'after':after,
             'conflict':conflict}
    state['history'].append(event)
    if conflict:
        state['status'] = 'EXPERT_REVIEW_REQUIRED'
        state['pending_task'] = None
        state['ranking'] = []
        return state
    if len(after)==1:
        state['status'] = 'AWAIT_HUMAN_CONFIRMATION'
        state['pending_task'] = None
        state['ranking'] = []
        return state
    state['round'] += 1
    state['ranking'] = adapter.rank(after, state['used_tests'])
    state['pending_task'] = adapter.next_test(after,state['used_tests'])
    state['status'] = ('WAITING_MEASUREMENT' if state['pending_task'] else 'EXPERT_REVIEW_REQUIRED')
    return state


def confirm_fault(adapter, state, fault_id, operator):
    if state['status'] != 'AWAIT_HUMAN_CONFIRMATION':
        raise ValueError('尚未进入待人工确认阶段')
    if fault_id not in state['beliefs']:
        raise ValueError('必须先人工复核与当前候选相一致的模拟故障')
    state['confirmed_fault']={'id':fault_id,'name':adapter.faults[fault_id]['name'],
                              'operator':operator,'simulated':True}
    state['status']='WAITING_REPAIR_RECORD'
    return state


def record_repair(state, operator, note):
    if state['status'] != 'WAITING_REPAIR_RECORD':
        raise ValueError('必须先完成人工确认')
    state['repair_record']={'operator':operator,'note':note,'simulated':True}
    state['status']='WAITING_RETEST'
    return state


def apply_retest(adapter, state, retest_id, result, operator):
    if state['status'] != 'WAITING_RETEST':
        raise ValueError('当前不在复检阶段')
    if retest_id not in adapter.retests:
        raise ValueError('未经定义的复检项目')
    if result not in ('pass','fail'):
        raise ValueError('复检结果必须为pass/fail')
    state['retest_results'][retest_id]={'result':result,'operator':operator,'simulated':True}
    if all(state['retest_results'].get(t,{}).get('result')=='pass' for t in adapter.retests):
        state['status']='CLOSED_SIMULATION'
    return state
