"use strict";

// 对照实验：只改第 4 行引号里的一个单词 plain <-> flow，保存后 Ctrl+F5 刷新页面即可，无需重启服务。
const DIALOGUE_MODE = "plain";

initializeOrangeDialogue();

function initializeOrangeDialogue() {
  const el = id => document.getElementById(id);
  const input = el("chatInput");
  const player = el("orangePlayer");
  const preview = el("recordPreview");
  const voice = el("orangeVoice");
  const transcribe = el("orangeTest");
  const native = el("nativeRecord");
  const isPlain = DIALOGUE_MODE === "plain";
  const modeLabel = mode => mode === "plain" ? "普通大模型" : "橙色流程控制";
  const title = (mode, model) => "AI 对话 · " + modeLabel(mode) + " · 云端 " + (model || "qwen-plus");
  const welcome = isPlain ? "你好，请问有什么问题？" : "我是铁道信号故障诊断智能体，请问有什么问题？";
  el("chatTitle").textContent = title(DIALOGUE_MODE);
  let state = {}, history = [], run = null, health = null, previewUrl = null;
  const note = text => { el("orangeStatus").textContent = text; };

  function appendChat(role, text) {
    const box = el("chatlog");
    const bubble = document.createElement("div");
    bubble.className = "bubble " + role;
    bubble.textContent = text;
    box.append(bubble);
    box.scrollTop = box.scrollHeight;
  }

  function controls() {
    const busy = !!run && run.mode !== "speaking";
    el("chatSend").disabled = busy;
    voice.disabled = busy && run.mode !== "auto";
    voice.textContent = run?.mode === "auto" ? "取消语音输入" : "语音输入";
    transcribe.disabled = busy && (run.mode !== "manual" || !run.finishRecording);
    transcribe.textContent = run?.mode === "manual" && run.finishRecording ? "结束录音并转写" : "浏览器录音";
    native.disabled = busy;
  }

  function reset() {
    run?.controller.abort();
    run = null;
    player.pause();
    player.hidden = true;
    state = {};
    history = [];
    input.value = "";
    el("chatlog").replaceChildren();
    appendChat("ai", welcome);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    preview.removeAttribute("src");
    el("previewRow").hidden = true;
    controls();
    note(serviceStatus());
  }

  function begin(mode) {
    if (run?.mode === "speaking") run.controller.abort();
    else if (run) return null;
    player.pause();
    preview.pause();
    player.hidden = true;
    const task = {mode, controller: new AbortController(), finishRecording: null};
    run = task;
    controls();
    return task;
  }

  async function request(path, value, task, binary = false) {
    const isAudio = value instanceof Blob;
    const response = await fetch("/api/orange/" + path, {
      method: "POST",
      headers: {"Content-Type": isAudio ? "audio/wav" : "application/json", "X-Dialogue-Client": "voice-page"},
      body: isAudio ? value : JSON.stringify(value),
      signal: task.controller.signal
    });
    if (binary && response.ok) return response.blob();
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "服务响应异常（HTTP " + response.status + "）。");
    return result;
  }

  async function processText(text, task) {
    note(isPlain ? "普通大模型正在回答…" : "橙色流程正在判断本轮观察…");
    const result = await request("chat", {mode: DIALOGUE_MODE, state, history: history.slice(-12), text}, task);
    if (run !== task) return;
    state = result.state;
    el("chatTitle").textContent = title(result.mode || DIALOGUE_MODE, result.model);
    history.push({role: "user", content: text}, {role: "assistant", content: result.answer});
    appendChat("user", text);
    appendChat("ai", result.answer);
    if (input.value.trim() === text) input.value = "";
    return result.answer;
  }

  function record(stream, context, task) {
    const signal = task.controller.signal;
    signal.throwIfAborted();
    return new Promise((resolve, reject) => {
      const source = context.createMediaStreamSource(stream);
      const worklet = new AudioWorkletNode(context, "orange-mic");
      const mute = context.createGain();
      mute.gain.value = 0;
      const chunks = [];
      let elapsed = 0;
      let lastSound = null;
      const manual = task.mode === "manual";
      const timer = setTimeout(() => finish(new Error("麦克风未传来可用音频，或等候说话超时。请检查输入设备，也可试用手动录音。")), 16500);

      function finish(error) {
        clearTimeout(timer);
        worklet.port.onmessage = null;
        source.disconnect();
        worklet.disconnect();
        mute.disconnect();
        signal.removeEventListener("abort", cancel);
        task.finishRecording = null;
        if (run === task) controls();
        if (error || elapsed < 0.25) {
          reject(error || new Error("录音太短，请重新录音。"));
          return;
        }
        const samples = new Float32Array(chunks.reduce((size, chunk) => size + chunk.length, 0));
        let offset = 0;
        for (const chunk of chunks) {
          samples.set(chunk, offset);
          offset += chunk.length;
        }
        const resampled = resampleTo16k(samples, context.sampleRate).subarray(0, 240000);
        resolve(createWave(resampled, 16000));
      }

      function cancel() { finish(new DOMException("已结束录音", "AbortError")); }
      signal.addEventListener("abort", cancel, {once: true});
      if (manual) {
        task.finishRecording = () => finish();
        controls();
      }
      worklet.port.onmessage = ({data}) => {
        chunks.push(data.samples);
        elapsed += data.samples.length / context.sampleRate;
        if (data.level >= 0.006) lastSound = elapsed;
        if (!manual && lastSound !== null && elapsed - lastSound >= 0.8) finish();
        else if (elapsed >= 14.8) {
          finish(manual || lastSound !== null ? null : new Error("没有检测到说话声。请检查麦克风音量，或用手动录音转写。"));
        }
      };
      source.connect(worklet);
      worklet.connect(mute).connect(context.destination);
    });
  }

  function play(url, signal) {
    signal.throwIfAborted();
    return new Promise((resolve, reject) => {
      function done(error) {
        player.onended = player.onerror = null;
        signal.removeEventListener("abort", cancel);
        if (error) reject(error);
        else resolve();
      }
      function cancel() {
        player.pause();
        done(new DOMException("已结束播报", "AbortError"));
      }
      signal.addEventListener("abort", cancel, {once: true});
      player.onended = () => done();
      player.onerror = () => done(new Error("音频加载失败，请检查网络。"));
      player.src = url;
      player.hidden = false;
      player.play().catch(error => {
        if (!signal.aborted && error.name === "NotAllowedError") note("浏览器拦截自动播放，请点击播放器，播完后继续对话。");
        else if (!signal.aborted) done(new Error("音频播放失败。"));
      });
    });
  }

  async function speak(text, task) {
    note("正在合成语音…");
    let url;
    try {
      ({url} = await request("speak", {text}, task));
    } catch (error) {
      if (task.controller.signal.aborted) throw error;
      const speaker = window.speechSynthesis;
      const mandarin = speaker?.getVoices().find(voice => /^zh[-_]/i.test(voice.lang));
      if (!mandarin) throw error;
      note("正在用系统中文语音播报…");
      return new Promise((resolve, reject) => {
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.voice = mandarin;
        utterance.lang = mandarin.lang;
        const signal = task.controller.signal;
        function done(error) {
          signal.removeEventListener("abort", cancel);
          error ? reject(error) : resolve();
        }
        function cancel() {
          speaker.cancel();
          done(new DOMException("已结束播报", "AbortError"));
        }
        signal.addEventListener("abort", cancel, {once:true});
        utterance.onend = () => done();
        utterance.onerror = () => done(new Error("系统中文语音播放失败。"));
        speaker.speak(utterance);
      });
    }
    if (task.controller.signal.aborted) return;
    note("正在播报…");
    await play(url, task.controller.signal);
  }

  async function recognize(audio, task) {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(audio);
    preview.src = previewUrl;
    el("previewRow").hidden = false;
    note("已录音，正在转写…");
    const result = await request("listen", audio, task);
    task.controller.signal.throwIfAborted();
    input.value = result.text;
    return result;
  }

  async function transcribeOnly(audio, task) {
    const result = await recognize(audio, task);
    input.focus();
    note("已通过" + result.source + "转写。请核对输入框中的文字。" + (result.detail || ""));
  }

  async function microphone(task) {
    const policy = document.permissionsPolicy || document.featurePolicy;
    if (policy?.allowsFeature("microphone") === false) {
      throw new Error("当前内嵌页面未获麦克风权限。请点“本机麦克风录 5 秒”，或在 Edge、Chrome 打开当前地址。");
    }
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error("当前浏览器无法提供麦克风接口。请点“本机麦克风录 5 秒”，或用 Edge、Chrome 打开当前地址。");
    }
    const signal = task.controller.signal;
    let stream;
    const context = new AudioContext();
    const resumed = context.resume().then(() => null, error => error);
    try {
      note("正在请求麦克风权限…");
      stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}});
      signal.throwIfAborted();
      const resumeError = await resumed;
      if (resumeError) throw resumeError;
      await context.audioWorklet.addModule("/static/orange-mic.js");
      const manual = task.mode === "manual";
      signal.throwIfAborted();
      note(manual ? "正在录音。说完点击“结束录音并转写”。" : "正在听，说完停顿后，文字会填入发送框。");
      const audio = await record(stream, context, task);
      stream.getTracks().forEach(track => track.stop());
      await transcribeOnly(audio, task);
    } finally {
      stream?.getTracks().forEach(track => track.stop());
      await context.close();
    }
  }

  async function operate(mode, action, errorPrefix) {
    const task = begin(mode);
    if (!task) return;
    try {
      await action(task);
    } catch (error) {
      if (run !== task || task.controller.signal.aborted) return;
      const microphoneErrors = {
        NotAllowedError: "浏览器未获得麦克风权限。可允许访问，或点“本机麦克风录 5 秒”。",
        NotFoundError: "浏览器未找到麦克风。请检查输入设备，或试用本机录音。",
        NotReadableError: "浏览器无法读取麦克风，请检查设备是否被占用。"
      };
      note(microphoneErrors[error.name] || errorPrefix + error.message);
    } finally {
      if (run === task) {
        run = null;
        controls();
      }
    }
  }

  async function sendText() {
    const text = input.value.trim();
    if (!text) return;
    await operate("text", async task => {
      const answer = await processText(text, task);
      if (run !== task) return;
      task.mode = "speaking";
      controls();
      try {
        await speak(answer, task);
        if (run === task) note("可以继续提问。");
      } catch (error) {
        if (run === task) note("回复已显示，语音播放失败。" + error.message);
      }
    }, "对话失败。");
  }

  voice.onclick = () => {
    if (run?.mode === "auto") {
      run.controller.abort();
      run = null;
      controls();
      note("已取消语音输入。");
      return;
    }
    operate("auto", microphone, "语音对话中断。");
  };
  transcribe.onclick = () => {
    if (run?.finishRecording) run.finishRecording();
    else operate("manual", microphone, "录音转写失败。");
  };
  native.onclick = () => operate("native", async task => {
    note("本机麦克风正在录音（5 秒），请开始说话。");
    const audio = await request("local-record", {}, task, true);
    await transcribeOnly(audio, task);
  }, "本机录音转写失败。");
  el("orangeReset").onclick = reset;
  document.querySelector("form").onsubmit = event => {
    event.preventDefault();
    sendText();
  };
  function serviceStatus() {
    if (!health) return "正在检查语音服务…";
    if (health.configured) return "当前：" + modeLabel(DIALOGUE_MODE) + " · 云端 " + (health.model || "qwen-plus") + "；语音转写使用百炼。";
    if (health.offline_asr) return "本机离线转写可用。流程诊断和知识问答需在 .env 中配置百炼。";
    return health.detail;
  }
  reset();
  fetch("/api/orange/health").then(response => {
    if (!response.ok) throw new Error();
    return response.json();
  }).then(result => {
    health = result;
    el("chatTitle").textContent = title(DIALOGUE_MODE, result.model);
    if (!run) note(serviceStatus());
  }).catch(() => {
    health = {configured: false, detail: "无法读取语音服务状态，请重新启动本地服务。"};
    note(health.detail);
  });
}
