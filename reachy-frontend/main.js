import './style.css';
import { db } from './firebase-config.js';
import { collection, addDoc, query, orderBy, onSnapshot, serverTimestamp } from "firebase/firestore";

const stages = [
  { id: '1', title: 'Robot Eye View', description: 'Live Reachy camera feed with performance overlay.' },
  { id: '2', title: 'Laptop Camera View', description: 'Local laptop webcam stream for operator perspective.' },
  { id: '3', title: 'Chat & Voice Interaction', description: 'Voice-enabled chat mode with waveform and live bot responses.' },
  { id: '4', title: 'Image & Voice Mode', description: 'Capture images and keep the voice interaction history visible.' },
  { id: '5', title: 'Dual Camera View', description: 'Side-by-side robot and laptop cameras for full situational awareness.' }
];

let activeStage = localStorage.getItem('reachyStage') || '1';
let voiceMode = localStorage.getItem('reachyVoice') === 'true';
let backendUrl = localStorage.getItem('reachyBackendUrl') || '';
let recognition = null;
let stream = null;
let voiceActive = false;
let lastCapturedImage = '';

const messagesCol = collection(db, 'messages');
const q = query(messagesCol, orderBy('timestamp', 'asc'));

const appRoot = document.querySelector('#app');
appRoot.innerHTML = `
  <div class="app-grid">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-badge">Reachy</div>
        <div>
          <h1>Control Center</h1>
          <p>Hybrid local-cloud robot dashboard.</p>
        </div>
      </div>

      <div class="section">
        <h2>Modes</h2>
        <div class="stage-list" id="stage-list"></div>
      </div>

      <div class="section status-card">
        <div class="status-row">
          <span>Backend URL</span>
          <span id="backend-status">Offline</span>
        </div>
        <input id="backend-url" type="text" placeholder="https://xxxx.ngrok-free.app" value="${backendUrl}" />
        <button id="connect-backend">Connect</button>
      </div>

      <div class="section status-card">
        <div class="status-row">
          <span>Voice Mode</span>
          <button id="voice-toggle" class="pill">${voiceMode ? 'On' : 'Off'}</button>
        </div>
        <p class="status-note">Use browser speech recognition and TTS in stage 3/4.</p>
      </div>

      <div class="section footer-note">
        <small>Free stack: local LLM backend + hosted dashboard.</small>
      </div>
    </aside>

    <main class="workspace">
      <header class="workspace-header">
        <div>
          <p class="eyebrow">Stage ${activeStage}</p>
          <h2 id="stage-title"></h2>
          <p id="stage-desc" class="stage-desc"></p>
        </div>
        <div class="stage-meta">
          <span id="robot-status">Robot: Unknown</span>
          <span id="voice-status">Voice: ${voiceMode ? 'Enabled' : 'Muted'}</span>
        </div>
      </header>

      <section class="stage-panel" id="stage-panel"></section>
    </main>

    <aside class="chat-panel">
      <div class="chat-header">
        <div>
          <p class="eyebrow">Gemma Chat</p>
          <h3>Converse with Reachy</h3>
        </div>
      </div>
      <div class="messages" id="chat-box"></div>
      <div class="input-area">
        <input type="text" id="chat-input" placeholder="Ask Reachy something..." autocomplete="off" />
        <button id="send-btn">Send</button>
      </div>
    </aside>
  </div>
`;

const stageList = document.getElementById('stage-list');
const stageTitle = document.getElementById('stage-title');
const stageDesc = document.getElementById('stage-desc');
const stagePanel = document.getElementById('stage-panel');
const backendInput = document.getElementById('backend-url');
const connectButton = document.getElementById('connect-backend');
const voiceToggle = document.getElementById('voice-toggle');
const backendStatus = document.getElementById('backend-status');
const robotStatus = document.getElementById('robot-status');
const voiceStatus = document.getElementById('voice-status');
const chatBox = document.getElementById('chat-box');
const chatInput = document.getElementById('chat-input');
const sendBtn = document.getElementById('send-btn');

function updateBackendStatus() {
  if (backendUrl) {
    backendStatus.textContent = 'Configured';
    backendStatus.classList.add('status-online');
  } else {
    backendStatus.textContent = 'Offline';
    backendStatus.classList.remove('status-online');
  }
}

function renderStageButtons() {
  stageList.innerHTML = '';
  stages.forEach((stage) => {
    const button = document.createElement('button');
    button.className = `stage-button ${activeStage === stage.id ? 'active' : ''}`;
    button.textContent = `${stage.id}. ${stage.title}`;
    button.addEventListener('click', () => setActiveStage(stage.id));
    stageList.appendChild(button);
  });
}

function setActiveStage(stageId) {
  activeStage = stageId;
  localStorage.setItem('reachyStage', stageId);
  renderStageButtons();
  renderStage();
}

function setVoiceMode(enabled) {
  voiceMode = enabled;
  localStorage.setItem('reachyVoice', String(enabled));
  voiceToggle.textContent = enabled ? 'On' : 'Off';
  voiceStatus.textContent = `Voice: ${enabled ? 'Enabled' : 'Muted'}`;
}

function speakText(text) {
  if (!voiceMode || !window.speechSynthesis) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

async function initWebcam() {
  if (stream) return stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 360 }, audio: false });
    return stream;
  } catch (err) {
    console.warn('Webcam unavailable:', err);
    return null;
  }
}

async function renderStage() {
  const stage = stages.find((item) => item.id === activeStage);
  stageTitle.textContent = stage.title;
  stageDesc.textContent = stage.description;

  stagePanel.innerHTML = '';

  if (activeStage === '1') {
    const videoWrapper = document.createElement('div');
    videoWrapper.className = 'robot-view';
    const feed = document.createElement('img');
    feed.id = 'robot-feed';
    feed.alt = 'Robot eye video feed';
    feed.className = 'robot-feed';
    feed.src = backendUrl ? `${backendUrl.replace(/\/$/, '')}/video_feed` : '';
    feed.onerror = () => {
      feed.src = '';
      feed.alt = 'Video feed unavailable';
      feed.parentElement?.classList.add('video-unavailable');
    };
    videoWrapper.appendChild(feed);
    const overlay = document.createElement('div');
    overlay.className = 'video-overlay';
    overlay.innerHTML = `<span>FPS: 10</span><span>${backendUrl ? 'Backend connected' : 'Waiting for backend URL'}</span>`;
    videoWrapper.appendChild(overlay);
    stagePanel.appendChild(videoWrapper);
  }

  if (activeStage === '2') {
    const cameraArea = document.createElement('div');
    cameraArea.className = 'camera-card';
    cameraArea.innerHTML = `
      <div class="card-header"><h3>Laptop Camera</h3></div>
      <video id="webcam-video" autoplay muted playsinline class="camera-feed"></video>
      <div class="camera-footer">Allow browser access to your webcam for the laptop view.</div>
    `;
    stagePanel.appendChild(cameraArea);
    const video = document.getElementById('webcam-video');
    const userStream = await initWebcam();
    if (userStream && video) video.srcObject = userStream;
  }

  if (activeStage === '3') {
    const stageGrid = document.createElement('div');
    stageGrid.className = 'split-panel';
    stageGrid.innerHTML = `
      <div class="voice-mode-panel">
        <div class="card-header"><h3>Voice Interaction</h3></div>
        <div class="voice-status-row">
          <div><strong>Listening</strong></div>
          <div id="listen-status">${voiceActive ? 'Active' : 'Idle'}</div>
        </div>
        <div class="waveform" id="waveform"></div>
        <button id="listen-btn" class="pill pill-outline">Start Listening</button>
      </div>
      <div class="chat-preview-panel">
        <div class="card-header"><h3>Chat Preview</h3></div>
        <div class="stage-chat-note">Your latest messages appear in the right-hand chat panel.</div>
      </div>
    `;
    stagePanel.appendChild(stageGrid);
    setupSpeechRecognition();
  }

  if (activeStage === '4') {
    const imagePanel = document.createElement('div');
    imagePanel.className = 'image-voice-panel';
    imagePanel.innerHTML = `
      <div class="card-header"><h3>Current View</h3></div>
      <img id="captured-image" class="captured-image" src="${lastCapturedImage}" alt="Captured scene" />
      <div class="capture-actions">
        <button id="capture-btn" class="pill">Capture Image</button>
      </div>
      <div class="voice-log-note">Bot replies will speak automatically when voice mode is enabled.</div>
    `;
    stagePanel.appendChild(imagePanel);
    document.getElementById('capture-btn').addEventListener('click', async () => {
      const snapshot = await captureRobotFrame();
      if (snapshot) {
        lastCapturedImage = snapshot;
        document.getElementById('captured-image').src = snapshot;
      }
    });
  }

  if (activeStage === '5') {
    const dualPanel = document.createElement('div');
    dualPanel.className = 'dual-camera-grid';
    dualPanel.innerHTML = `
      <div class="dual-card">
        <div class="card-header"><h3>Robot Eye</h3></div>
        <img id="robot-feed-pip" class="dual-feed" src="${backendUrl ? `${backendUrl.replace(/\/$/, '')}/video_feed` : ''}" alt="Robot feed" />
      </div>
      <div class="dual-card">
        <div class="card-header"><h3>Laptop Cam</h3></div>
        <video id="webcam-dual" autoplay muted playsinline class="dual-feed"></video>
      </div>
    `;
    stagePanel.appendChild(dualPanel);
    const userStream = await initWebcam();
    const webcamDual = document.getElementById('webcam-dual');
    if (userStream && webcamDual) webcamDual.srcObject = userStream;
  }
}

function addLocalChatMessage(text, sender) {
  const message = document.createElement('div');
  message.className = `msg msg-${sender}`;
  message.textContent = text;
  chatBox.appendChild(message);
  chatBox.scrollTop = chatBox.scrollHeight;
}

async function sendToBackend(message) {
  if (!backendUrl) return null;
  try {
    const response = await fetch(`${backendUrl.replace(/\/$/, '')}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message })
    });
    const data = await response.json();
    return data.reply || data.error || null;
  } catch (err) {
    console.warn('Backend chat failed', err);
    return null;
  }
}

async function handleSend() {
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = '';
  addLocalChatMessage(text, 'user');

  try {
    await addDoc(messagesCol, { text, sender: 'user', timestamp: serverTimestamp() });
  } catch (error) {
    console.warn('Firestore write failed', error);
  }

  const backendReply = await sendToBackend(text);
  if (backendReply) {
    addLocalChatMessage(backendReply, 'bot');
    speakText(backendReply);
    try {
      await addDoc(messagesCol, { text: backendReply, sender: 'bot', timestamp: serverTimestamp() });
    } catch (error) {
      console.warn('Failed to save bot reply', error);
    }
  } else {
    addLocalChatMessage('Waiting for backend response... Check your ngrok / Localtunnel URL.', 'bot');
  }
}

function setupSpeechRecognition() {
  if (!window.SpeechRecognition && !window.webkitSpeechRecognition) {
    const placeholder = document.getElementById('listen-status');
    if (placeholder) placeholder.textContent = 'Browser does not support speech recognition.';
    return;
  }

  if (recognition) return;

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  recognition = new SpeechRecognition();
  recognition.lang = 'en-US';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.addEventListener('start', () => {
    voiceActive = true;
    updateVoicePanel();
  });

  recognition.addEventListener('end', () => {
    voiceActive = false;
    updateVoicePanel();
  });

  recognition.addEventListener('result', async (event) => {
    const transcript = event.results[0][0].transcript;
    if (transcript) {
      addLocalChatMessage(transcript, 'user');
      await sendToBackend(transcript).then((reply) => {
        if (reply) {
          addLocalChatMessage(reply, 'bot');
          speakText(reply);
        }
      });
    }
  });

  recognition.addEventListener('error', (event) => {
    console.warn('Speech recognition error', event.error);
    voiceActive = false;
    updateVoicePanel();
  });
}

function updateVoicePanel() {
  const listenStatus = document.getElementById('listen-status');
  if (listenStatus) listenStatus.textContent = voiceActive ? 'Listening…' : 'Idle';
  const waveform = document.getElementById('waveform');
  if (waveform) waveform.classList.toggle('listening', voiceActive);
  const listenBtn = document.getElementById('listen-btn');
  if (listenBtn) listenBtn.textContent = voiceActive ? 'Stop Listening' : 'Start Listening';
  if (listenBtn) listenBtn.onclick = () => {
    if (!recognition) return;
    if (voiceActive) {
      recognition.stop();
      voiceActive = false;
      updateVoicePanel();
    } else {
      recognition.start();
    }
  };
}

async function captureRobotFrame() {
  const robotFeed = document.getElementById('robot-feed');
  if (!robotFeed || !robotFeed.complete) return null;
  const canvas = document.createElement('canvas');
  canvas.width = robotFeed.naturalWidth || 640;
  canvas.height = robotFeed.naturalHeight || 360;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(robotFeed, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.8);
}

onSnapshot(q, (snapshot) => {
  chatBox.innerHTML = '';

  if (snapshot.empty) {
    const greetingDiv = document.createElement('div');
    greetingDiv.className = 'msg msg-bot';
    greetingDiv.textContent = 'Hello! I am Reachy. Connect the backend and start chatting.';
    chatBox.appendChild(greetingDiv);
  }

  snapshot.forEach((doc) => {
    const data = doc.data();
    const msgDiv = document.createElement('div');
    msgDiv.className = `msg msg-${data.sender || 'bot'}`;
    msgDiv.textContent = data.text;
    chatBox.appendChild(msgDiv);
  });

  chatBox.scrollTop = chatBox.scrollHeight;
});

connectButton.addEventListener('click', () => {
  const url = backendInput.value.trim();
  backendUrl = url;
  localStorage.setItem('reachyBackendUrl', backendUrl);
  updateBackendStatus();
  renderStage();
});

sendBtn.addEventListener('click', handleSend);
chatInput.addEventListener('keypress', (e) => {
  if (e.key === 'Enter') handleSend();
});

voiceToggle.addEventListener('click', () => {
  setVoiceMode(!voiceMode);
});

updateBackendStatus();
renderStageButtons();
renderStage();
`},{