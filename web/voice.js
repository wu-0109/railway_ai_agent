/* V0.3: Voice input is presentation-only until user explicitly submits an observation.
 * Cloud mode: browser getUserMedia -> 16kHz PCM16 mono WAV -> FastAPI -> Fun-ASR.
 * Browser mode: Web Speech Recognition/ SpeechSynthesis built in browser (availability varies).
 * Using ScriptProcessorNode is deliberately simplest cross-platform MVP; replace with
 * AudioWorklet for production latency/robustness. Never exposes the API key.
 */
let voiceRecorder=null;
let voiceOutput=null;
let voiceRecordingTimer=null;
let voiceOrigin=null;

function voiceNote(str){
  el('voiceParseStatus').textContent=str;
  el('notice').textContent=str;
}
function voiceMode(){return el('voiceProvider').value}
function isRecording(){return Boolean(voiceRecorder)}

function browserRecognize(target){
  const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!Recognition)throw new Error('此浏览器不支持Web Speech Recognition；改用云端ASR或直接输入文字');
  const rec=new Recognition();
  rec.lang='zh-CN';rec.interimResults=false;rec.continuous=false;
  const originCase=current?.id;
  rec.onresult=event=>{
    const text=event.results[0][0].transcript;
    if(originCase!==current?.id){voiceNote('诊断会话已切换，忽略旧语音结果');return}
    if(target==='chat'){
      el('chatInput').value=text;
      voiceNote('提问已放入聊天输入框。请核对文字后手动点击“发送”。');
    }else{
      el('voiceReview').value=text;
      voiceNote('检查反馈已转文字。请核对后点击“解析为检查反馈”。');
    }
  };
  rec.onerror=event=>voiceNote('浏览器识别失败：'+event.error+'，可改用云端ASR或手动输入');
  rec.start();
  voiceNote('请对着耳麦说话，识别完成后会自动停止…');
}

async function startCloudRecording(target){
  if(!window.isSecureContext)throw new Error('麦克风需要HTTPS或localhost。请先在电脑本机http://127.0.0.1:8000调试');
  if(!navigator.mediaDevices?.getUserMedia)throw new Error('浏览器不支持麦克风采集，检查权限或改用文字输入');
  const state=await api('/api/health');
  if(!state.voice_cloud_configured)throw new Error('百炼云端语音未配置：检查.env中的API Key和Workspace ID');
  const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
  try{
    const AudioCtx=window.AudioContext||window.webkitAudioContext;
    const audioContext=new AudioCtx();
    const input=audioContext.createMediaStreamSource(stream);
    // This teaching version is intentionally push-to-talk. ScriptProcessorNode is deprecated,
    // but avoids a build step; migrate to AudioWorklet in production.
    const processor=audioContext.createScriptProcessor(4096,1,1);
    const chunks=[];
    processor.onaudioprocess=(event)=>{
      chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      event.outputBuffer.getChannelData(0).fill(0);
    };
    input.connect(processor);processor.connect(audioContext.destination);
    voiceRecorder={stream,audioContext,input,processor,chunks,inputRate:audioContext.sampleRate,
                   target,caseId:current?.id,taskId:current?.pending_task?.id};
    voiceOrigin=target;
    const btn=el(target==='chat'?'voiceChatBtn':'voiceMeasurementBtn');
    btn.textContent='■ 点击结束录音并识别';
    voiceNote('云端语音录音中，请直接说话，结束时再次点击同一个按钮（最多15秒）');
    voiceRecordingTimer=setTimeout(()=>stopCloudRecording().catch(e=>voiceNote('识别失败：'+e.message)),14000);
  }catch(err){stream.getTracks().forEach(t=>t.stop());throw err}
}

async function stopCloudRecording(){
  const session=voiceRecorder;
  if(!session)return;
  voiceRecorder=null;
  if(voiceRecordingTimer){clearTimeout(voiceRecordingTimer);voiceRecordingTimer=null}
  el('voiceChatBtn').textContent='🎙 口述提问';
  el('voiceMeasurementBtn').textContent='🎙 口述测量结果';
  session.processor.disconnect();session.input.disconnect();
  session.stream.getTracks().forEach(t=>t.stop());
  await session.audioContext.close();
  const allLength=session.chunks.reduce((n,x)=>n+x.length,0);
  if(!allLength)throw new Error('没有采集到有效音频，请检查麦克风');
  const all=new Float32Array(allLength);
  let off=0;for(const chunk of session.chunks){all.set(chunk,off);off+=chunk.length}
  const resampled=resampleTo16k(all,session.inputRate);
  if(resampled.length<4000)throw new Error('录音太短，至少说话0.25秒');
  const wav=createWave(resampled,16000);
  const form=new FormData();form.append('audio',wav,'voice.wav');
  voiceNote('录音已结束，云端ASR识别中…');
  const response=await fetch('/api/voice/asr',{method:'POST',body:form});
  const payload=await response.json().catch(()=>({detail:'服务端响应不是JSON'}));
  if(!response.ok)throw new Error(payload.detail||`ASR HTTP ${response.status}`);
  if(session.caseId!==current?.id ||
     (session.target==='measure'&&session.taskId!==current?.pending_task?.id)){
    voiceNote('会话或待办任务已变化，旧录音文字不能自动关联新任务');return
  }
  if(session.target==='chat'){
    el('chatInput').value=payload.text;
    voiceNote('云端ASR已转写提问。请核对后点击聊天框“发送”。');
  }else{
    el('voiceReview').value=payload.text;
    voiceNote('云端ASR已转写测量反馈。请先核对，再点击“解析为检查反馈”。');
  }
}

async function voiceStart(target){
  try{
    if(!current)throw new Error('请先开始模拟诊断会话');
    if(target==='measure'&&current.status!=='WAITING_MEASUREMENT')throw new Error('当前无待执行的模拟检查');
    if(voiceMode()==='browser')browserRecognize(target);
    else if(isRecording()){
      if(voiceRecorder.target!==target)throw new Error('请先结束当前录音');
      await stopCloudRecording();
    }else await startCloudRecording(target);
  }catch(e){voiceNote('语音输入失败：'+e.message)}
}

async function parseVoiceMeasurement(){
  try{
    if(!current||current.status!=='WAITING_MEASUREMENT')throw new Error('没有等待反馈的任务卡');
    const text=el('voiceReview').value.trim();
    if(!text)throw new Error('请先口述或输入本轮检查结果');
    const response=await api(`/api/cases/${current.id}/voice/parse`,{
      method:'POST',body:JSON.stringify({text})
    });
    if(response.suggested_result){
      if(response.pending_test_id!==current.pending_task?.id)throw new Error('任务卡已经更新，必须重新核对');
      el('observation').value=response.suggested_result;
      el('obsConfirm').checked=false; // Mandatory human confirmation; NEVER auto-submit
      voiceNote(`识别候选：${response.suggested_result}。${response.reason}。请查看中间任务卡并勾选确认，然后点击“确认提交本轮结果”。`);
    }else voiceNote(`不能直接记为测量事实：${response.reason}。请改写或用任务卡手动选择。`);
  }catch(e){voiceNote('解析失败：'+e.message)}
}

async function speakCloudOrBrowser(content){
  const text=(content||'').trim().slice(0,300);
  if(!text)throw new Error('没有可播报文字');
  if(voiceMode()==='browser'){
    if(!('speechSynthesis' in window))throw new Error('当前浏览器不支持语音播报');
    speechSynthesis.cancel();
    let utter=new SpeechSynthesisUtterance(text);
    utter.lang='zh-CN';utter.rate=0.95;
    speechSynthesis.speak(utter);
    return;
  }
  voiceNote('云端TTS语音合成中…');
  const response=await fetch('/api/voice/tts',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})
  });
  if(!response.ok){
    const error=await response.json().catch(()=>({detail:`HTTP ${response.status}`}));
    throw new Error(error.detail||'TTS生成失败');
  }
  const blob=await response.blob();
  const url=URL.createObjectURL(blob);
  if(voiceOutput){voiceOutput.pause();voiceOutput.src=''}
  voiceOutput=new Audio(url);
  voiceOutput.onended=()=>URL.revokeObjectURL(url);
  await voiceOutput.play();
  voiceNote('语音播报中。');
}
function taskSpeech(){
  if(!current?.pending_task)return '当前没有待执行的模拟检查。';
  const t=current.pending_task;
  return `第${current.round}轮教学模拟检查。${t.name}。${t.description}请核对任务卡并手动反馈结果。`;
}
el('voiceChatBtn').onclick=()=>voiceStart('chat');
el('voiceMeasurementBtn').onclick=()=>voiceStart('measure');
el('voiceParseBtn').onclick=()=>parseVoiceMeasurement();
el('voiceTaskSpeak').onclick=()=>speakCloudOrBrowser(taskSpeech()).catch(e=>voiceNote('任务播报失败：'+e.message));
el('voiceReplySpeak').onclick=()=>speakCloudOrBrowser(lastSpeakText).catch(e=>voiceNote('回复播报失败：'+e.message));
// Original quick buttons now share the configurable provider; no duplicate voice logic.
el('micBtn').onclick=()=>voiceStart('chat');
el('ttsBtn').onclick=()=>speakCloudOrBrowser(lastSpeakText).catch(e=>voiceNote('播报失败：'+e.message));
