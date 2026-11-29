"""可选LangGraph工作流：真实interrupt/Command(resume=...)演示。
使用SqliteSaver保留检查点。仅供单进程教学演示，未经并发与生产安全验证。
未安装LangGraph时FastAPI仍可运行，自动使用等效的本地状态机。
"""
from typing import Any, TypedDict


class FlowState(TypedDict, total=False):
    case_id: str
    stage: str
    next_task: dict | None
    observation: dict | None


class WorkflowBridge:
    def __init__(self, adapter):
        from langgraph.graph import StateGraph, START, END
        from langgraph.types import interrupt
        from langgraph.checkpoint.sqlite import SqliteSaver
        from pathlib import Path
        import sqlite3
        from .store import get_case, update_case
        from .engine import apply_observation

        self._get_case=get_case
        self._Command=__import__('langgraph.types',fromlist=['Command']).Command
        builder=StateGraph(FlowState)

        def plan_node(state: FlowState):
            case=get_case(state['case_id'])
            return {'stage':case['status'],'next_task':case['pending_task']}

        def choose(state: FlowState):
            return 'wait' if state.get('stage')=='WAITING_MEASUREMENT' else 'finish'

        def wait_node(state: FlowState):
            # interrupt before physical actions; no side effects occur before pause.
            submitted=interrupt({'kind':'await_measurement',
                                 'test_id':state['next_task']['id'],
                                 'task':state['next_task'],
                                 'simulation_only':True})
            return {'observation':submitted}

        def apply_node(state: FlowState):
            case_id=state['case_id']
            obs=state['observation']
            update_case(case_id, lambda s: apply_observation(
                adapter,s,obs['test_id'],obs['result'],obs.get('operator','student'),
                obs.get('source','manual')))
            return {'observation':None}

        builder.add_node('plan',plan_node)
        builder.add_node('wait',wait_node)
        builder.add_node('apply',apply_node)
        builder.add_edge(START,'plan')
        builder.add_conditional_edges('plan',choose,{'wait':'wait','finish':END})
        builder.add_edge('wait','apply')
        builder.add_edge('apply','plan')
        checkpoint_path=Path(__file__).resolve().parent.parent / "runtime" / "graph_checkpoints.sqlite3"
        checkpoint_path.parent.mkdir(parents=True,exist_ok=True)
        self._checkpoint_connection=sqlite3.connect(checkpoint_path,check_same_thread=False)
        self.graph=builder.compile(checkpointer=SqliteSaver(self._checkpoint_connection))

    def start(self, case_id):
        return self.graph.invoke({'case_id':case_id},
                                 {'configurable':{'thread_id':case_id}})

    def submit(self, case_id, observation):
        return self.graph.invoke(self._Command(resume=observation),
                                 {'configurable':{'thread_id':case_id}})
