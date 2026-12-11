const element = (id) => document.getElementById(id);
const ui = {
  authView: element("auth-view"),
  authTitle: element("auth-title"),
  authDescription: element("auth-description"),
  authForm: element("auth-form"),
  authError: element("auth-error"),
  authSubmit: element("auth-submit"),
  loginMode: element("login-mode"),
  registerMode: element("register-mode"),
  username: element("username"),
  password: element("password"),
  chatView: element("chat-view"),
  account: element("account"),
  accountName: element("account-name"),
  accountAvatar: element("account-avatar"),
  logout: element("logout"),
  newChat: element("new-chat"),
  historyEmpty: element("history-empty"),
  sessions: element("sessions"),
  timeline: element("timeline"),
  welcome: element("welcome"),
  messages: element("messages"),
  topics: element("topics"),
  composer: element("composer"),
  input: element("message"),
  send: element("send"),
  chatError: element("chat-error"),
  count: element("message-count"),
  status: element("composer-status"),
};

const keys = { token: "campus-token", active: "campus-active-chat" };
const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const dateFormat = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });
const state = {
  token: sessionStorage.getItem(keys.token),
  activeId: null,
  sessions: [],
  mode: "login",
  authBusy: false,
  busy: false,
};

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function api(path, { method = "GET", body, protectedRoute = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (protectedRoute && state.token) headers.Authorization = "Bearer " + state.token;

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new Error("Не удалось связаться с сервером. Проверьте, запущено ли приложение.");
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail;
    const message = typeof detail === "string" ? detail : detail?.[0]?.message;
    if (protectedRoute && response.status === 401) {
      signOut(message || "Войдите снова.");
    }
    throw new ApiError(response.status, message || "Не удалось выполнить запрос.");
  }
  return data;
}

function showError(target, message = "") {
  target.textContent = message;
  target.hidden = !message;
}

function setAuthMode(mode) {
  state.mode = mode;
  const registering = mode === "register";
  ui.loginMode.classList.toggle("active", !registering);
  ui.registerMode.classList.toggle("active", registering);
  ui.loginMode.setAttribute("aria-pressed", String(!registering));
  ui.registerMode.setAttribute("aria-pressed", String(registering));
  ui.authTitle.textContent = registering ? "Создать аккаунт" : "Войти в чат";
  ui.authDescription.textContent = registering
    ? "Придумайте логин и пароль, чтобы сохранить историю своих диалогов."
    : "Войдите, чтобы читать свои диалоги и задавать новые вопросы.";
  ui.authSubmit.textContent = registering ? "Зарегистрироваться" : "Войти";
  ui.password.autocomplete = registering ? "new-password" : "current-password";
  showError(ui.authError);
}

function setAuthBusy(busy) {
  state.authBusy = busy;
  for (const control of [ui.authSubmit, ui.loginMode, ui.registerMode, ui.username, ui.password]) {
    control.disabled = busy;
  }
  ui.authSubmit.textContent = busy ? "Подождите…" : state.mode === "register" ? "Зарегистрироваться" : "Войти";
}

function setBusy(busy, status = "Enter, чтобы отправить") {
  state.busy = busy;
  for (const control of [ui.logout, ui.newChat, ui.input, ...ui.sessions.querySelectorAll("button"), ...ui.topics.querySelectorAll("button")]) {
    control.disabled = busy;
  }
  ui.status.textContent = status;
  updateInput();
}

function updateInput() {
  ui.count.textContent = ui.input.value.length + " / 1000";
  ui.send.disabled = state.busy || !ui.input.value.trim();
}

function signOut(message = "") {
  state.token = null;
  state.sessions = [];
  state.activeId = null;
  sessionStorage.removeItem(keys.token);
  sessionStorage.removeItem(keys.active);
  ui.accountName.textContent = "";
  ui.accountAvatar.textContent = "";
  ui.input.value = "";
  ui.username.value = "";
  ui.password.value = "";
  ui.account.hidden = true;
  ui.chatView.hidden = true;
  ui.authView.hidden = false;
  ui.sessions.replaceChildren();
  ui.messages.replaceChildren();
  setAuthMode("login");
  setBusy(false);
  showError(ui.chatError);
  showError(ui.authError, message);
}

function setActive(id) {
  state.activeId = id;
  if (id === null) sessionStorage.removeItem(keys.active);
  else sessionStorage.setItem(keys.active, String(id));
}

function renderSessions() {
  ui.historyEmpty.hidden = state.sessions.length > 0;
  ui.sessions.replaceChildren();
  for (const session of state.sessions) {
    const button = document.createElement("button");
    const title = document.createElement("strong");
    const date = document.createElement("small");
    button.type = "button";
    button.className = "session-button";
    button.disabled = state.busy;
    button.setAttribute("aria-current", String(session.id === state.activeId));
    title.textContent = session.title || "Новый диалог";
    date.textContent = dateFormat.format(new Date(session.created_at));
    button.title = title.textContent;
    button.append(title, date);
    button.addEventListener("click", () => switchSession(session.id));
    ui.sessions.append(button);
  }
}

function renderMessages(messages, append = false) {
  if (!append) ui.messages.replaceChildren();
  const fragment = document.createDocumentFragment();
  for (const message of messages) {
    const row = document.createElement("article");
    row.className = "message-row " + message.sender;
    if (message.sender === "bot") {
      const avatar = document.createElement("span");
      avatar.className = "brand-mark";
      avatar.setAttribute("aria-hidden", "true");
      avatar.append(document.createElement("i"));
      row.append(avatar);
    }

    const block = document.createElement("div");
    const meta = document.createElement("div");
    const sender = document.createElement("span");
    const time = document.createElement("time");
    const bubble = document.createElement("p");
    block.className = "message-block";
    meta.className = "message-meta";
    bubble.className = "bubble";
    sender.textContent = message.sender === "bot" ? "Кампус Помощь" : "Вы";
    time.dateTime = message.created_at;
    time.textContent = timeFormat.format(new Date(message.created_at));
    bubble.textContent = message.text;
    meta.append(sender, time);
    block.append(meta, bubble);
    row.append(block);
    fragment.append(row);
  }

  ui.messages.append(fragment);
  ui.welcome.hidden = ui.messages.childElementCount > 0;
  ui.timeline.scrollTop = ui.timeline.scrollHeight;
}

async function loadHistory(id) {
  const messages = await api("/chat/history/" + id);
  setActive(id);
  renderSessions();
  renderMessages(messages);
}

async function openApp(user) {
  ui.authView.hidden = true;
  ui.chatView.hidden = false;
  ui.account.hidden = false;
  ui.accountName.textContent = user.username;
  ui.accountAvatar.textContent = user.username.charAt(0);
  showError(ui.chatError);
  setBusy(true, "Загружаю диалоги…");

  try {
    state.sessions = await api("/chat/sessions");
    renderSessions();
    const previousId = Number(sessionStorage.getItem(keys.active));
    const last = state.sessions.find((session) => session.id === previousId) || state.sessions[0];
    if (last) await loadHistory(last.id);
    else renderMessages([]);
  } catch (error) {
    if (state.token) showError(ui.chatError, error.message);
  } finally {
    setBusy(false);
  }
}

async function switchSession(id) {
  if (state.busy || id === state.activeId) return;
  showError(ui.chatError);
  setBusy(true, "Загружаю историю…");

  try {
    await loadHistory(id);
    ui.input.value = "";
  } catch (error) {
    if (state.token) showError(ui.chatError, error.message);
  } finally {
    setBusy(false);
  }
}

async function createSession() {
  const session = await api("/chat/session", { method: "POST" });
  state.sessions.unshift(session);
  setActive(session.id);
  renderSessions();
  renderMessages([]);
  return session.id;
}

async function startNewChat() {
  if (state.busy) return;
  showError(ui.chatError);
  setBusy(true, "Открываю новый диалог…");
  try {
    await createSession();
    ui.input.value = "";
  } catch (error) {
    if (state.token) showError(ui.chatError, error.message);
  } finally {
    setBusy(false);
    if (state.token) ui.input.focus();
  }
}

async function sendMessage(event) {
  event.preventDefault();
  if (state.busy) return;

  const text = ui.input.value.trim();
  if (!text) return;
  showError(ui.chatError);
  setBusy(true, "Жду ответа…");

  try {
    const id = state.activeId ?? await createSession();
    const pair = await api("/chat/message", { method: "POST", body: { session_id: id, text } });
    state.sessions = state.sessions.map((session) => session.id === id ? pair.session : session);
    renderSessions();
    renderMessages([pair.user_message, pair.bot_message], true);
    ui.input.value = "";
  } catch (error) {
    if (state.token) showError(ui.chatError, error.message);
  } finally {
    setBusy(false);
    if (state.token) ui.input.focus();
  }
}

async function submitCredentials(event) {
  event.preventDefault();
  if (state.authBusy) return;
  showError(ui.authError);
  setAuthBusy(true);

  const body = { username: ui.username.value.trim(), password: ui.password.value };
  try {
    if (state.mode === "register") {
      await api("/auth/register", { method: "POST", body, protectedRoute: false });
    }
    const login = await api("/auth/login", { method: "POST", body, protectedRoute: false });
    state.token = login.access_token;
    sessionStorage.setItem(keys.token, state.token);
    ui.password.value = "";
    await openApp(login.user);
  } catch (error) {
    showError(ui.authError, error.message);
  } finally {
    setAuthBusy(false);
  }
}

async function restoreLogin() {
  updateInput();
  if (!state.token) return;
  setAuthBusy(true);
  try {
    await openApp(await api("/auth/me"));
  } catch (error) {
    if (state.token) signOut(error.message);
  } finally {
    setAuthBusy(false);
  }
}

ui.loginMode.addEventListener("click", () => setAuthMode("login"));
ui.registerMode.addEventListener("click", () => setAuthMode("register"));
ui.authForm.addEventListener("submit", submitCredentials);
ui.logout.addEventListener("click", () => signOut());
ui.newChat.addEventListener("click", startNewChat);
ui.composer.addEventListener("submit", sendMessage);
ui.input.addEventListener("input", updateInput);
ui.input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    ui.composer.requestSubmit();
  }
});
ui.topics.addEventListener("click", (event) => {
  const topic = event.target.closest("button[data-prompt]");
  if (!topic || state.busy) return;
  ui.input.value = topic.dataset.prompt;
  updateInput();
  ui.input.focus();
});

restoreLogin();
