"""可选的通义Qwen文字说明。模型不决定测试、端子或安全许可。"""
import os

SYSTEM = '''你是铁路信号教学模拟系统的对话说明助手。只讨论用户当前的“演示案例”，不得输出现场带电测量步骤、真实端子、跳过许可或操作联锁的指令。
严格根据提供的结构化状态和已经审核的知识片段解释任务和证据，不得编造新的测试编号、测点、电压、故障结论。
你不是诊断决策引擎；你不得决定下一项测点、修改概率或代表人工确认故障。
若询问真实检修步骤，必须提示以厂家/学校批准测试卡和专业人员确认为准。普通回复不超过150字。'''


def explain(text, snapshot, facts):
    """返回 (answer, source)；无Key或调用失败自动退回本地规则解释。"""
    key = os.environ.get('DASHSCOPE_API_KEY','').strip()
    if not key:
        return fallback(text, snapshot, facts), 'offline-rule'
    try:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=os.environ.get(
            'QWEN_BASE_URL','https://dashscope.aliyuncs.com/compatible-mode/v1'),
            timeout=20.0, max_retries=1)
        simple_context = {
            '状态':snapshot['status'], '症状':snapshot['symptom'],
            '候选':snapshot['beliefs'],
            '当前模拟任务':snapshot.get('pending_task'),
            '已记录结果':snapshot['history'][-4:],
            '已批准的参考资料':[{'content':f['content'],'source':f['source']} for f in facts],
            '安全标识':'DEMO_ONLY'
        }
        import json
        message = json.dumps(simple_context, ensure_ascii=False)
        response=client.chat.completions.create(
            model=os.environ.get('QWEN_MODEL','qwen-plus'),
            messages=[{'role':'system','content':SYSTEM},
                      {'role':'user','content':'仅根据下述任务状态和依据回答：'+message+'\n问题：'+text}],
            temperature=0.1,max_tokens=280)
        out=(response.choices[0].message.content or '').strip()
        return (out or fallback(text,snapshot,facts)), 'qwen-api'
    except Exception:
        return fallback(text,snapshot,facts) + '（云端接口未成功，本轮已使用离线说明）', 'offline-fallback'


def fallback(text, s, facts):
    text=text.strip()
    card=s.get('pending_task')
    if any(x in text for x in ('为什么','依据','原因')):
        if card:
            return f'当前模拟检查为「{card["name"]}」，信息增益{card["information_gain"]:.3f} bit。用于区分剩余候选，注意它不是真实电路测点。'
        return '当前没有待测任务。请查看已记录证据、候选故障和流程状态。'
    if any(x in text for x in ('重复','再说','下一步','任务')):
        return f'当前模拟任务：{card["name"]}。{card["description"]} 请使用任务卡确认后反馈。' if card else '当前没有待测任务，请查看界面状态。'
    if any(x in text for x in ('2DQJ','FBJ','DBJ','继电器','反位')):
        return '根据实训说明书的状态示例，反位时2DQJ落下、FBJ吸起。此事实不代表真实测点授权；本软件仅使用虚构诊断数据。'
    if any(x in text for x in ('测量','正常','异常','结果','伏','安','欧')):
        return '已收到你的文字描述，但为了防止语音或文本误识别，本系统不会直接把聊天内容提交为测量事实。请在任务卡中选择结果并点击“确认提交”。'
    if s['status']=='CLOSED_SIMULATION':
        return '当前教学模拟已完成故障确认、维修记录和三项复检；不代表真实铁路设备已恢复。'
    return '我是诊断会话说明助手。可询问“为什么选这个检查”“下一步任务是什么”，或在任务卡中手动提交经确认的模拟结果。'
