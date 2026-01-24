/** 
 * Accountability App Beta 4.0
 * Secure Identity & Social System
 */

// --- SECURITY MANAGER (PBKDF2 Hashing) ---
class SecurityManager {
    static async hashPassword(password, salt = null) {
        const encoder = new TextEncoder();
        const pwdKey = await crypto.subtle.importKey(
            'raw', encoder.encode(password),
            { name: 'PBKDF2' }, false, ['deriveBits', 'deriveKey']
        );

        const saltBuffer = salt ?
            this.base64ToBuffer(salt) :
            crypto.getRandomValues(new Uint8Array(16));

        const key = await crypto.subtle.deriveKey(
            {
                name: 'PBKDF2',
                salt: saltBuffer,
                iterations: 100000,
                hash: 'SHA-256'
            },
            pwdKey,
            { name: 'AES-GCM', length: 256 },
            true, ['encrypt', 'decrypt']
        );

        const exportedKey = await crypto.subtle.exportKey('raw', key);
        return {
            hash: this.bufferToBase64(exportedKey),
            salt: this.bufferToBase64(saltBuffer)
        };
    }

    static bufferToBase64(buf) {
        return btoa(String.fromCharCode(...new Uint8Array(buf)));
    }

    static base64ToBuffer(base64) {
        return Uint8Array.from(atob(base64), c => c.charCodeAt(0));
    }

    static generateMFA() {
        return Math.floor(100000 + Math.random() * 900000).toString();
    }
}

// --- GLOBAL STATE ---
const state = {
    users: JSON.parse(localStorage.getItem('acc_users')) || [],
    currentUser: JSON.parse(localStorage.getItem('acc_current_user')) || null,
    friendships: JSON.parse(localStorage.getItem('acc_friendships')) || [],
    tasks: JSON.parse(localStorage.getItem('acc_tasks')) || [],
    messages: JSON.parse(localStorage.getItem('acc_messages')) || [],
    logs: JSON.parse(localStorage.getItem('acc_logs')) || [],
    currentView: 'dashboard',
    mode: 'doing', // 'doing' or 'accountability'
    mfaSession: null,
    calendarDate: new Date(),
    activeChatId: null
};

// --- CALENDAR LOGIC ---
function renderCalendar() {
    const grid = document.getElementById('calendar-grid');
    const monthYearLabel = document.getElementById('calendar-month-year');
    if (!grid || !monthYearLabel) return;

    grid.innerHTML = '';
    const date = state.calendarDate;
    const year = date.getFullYear();
    const month = date.getMonth();

    monthYearLabel.textContent = date.toLocaleString('default', { month: 'long', year: 'numeric' });

    const firstDay = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();

    // Fill empty cells
    for (let i = 0; i < firstDay; i++) {
        grid.appendChild(document.createElement('div'));
    }

    const today = new Date();
    const isCurrentMonth = today.getFullYear() === year && today.getMonth() === month;

    for (let d = 1; d <= daysInMonth; d++) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day';
        if (isCurrentMonth && d === today.getDate()) cell.classList.add('today');

        const taskDateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
        // Note: Our current tasks don't have a 'date' field, only 'created' and 'time'.
        // For simplicity in this demo, we'll match by 'created' date or just show placeholders.
        // In a real app, tasks would have a target date.
        const dayTasks = state.tasks.filter(t => t.creatorId === state.currentUser.id && t.created.startsWith(taskDateStr));

        cell.innerHTML = `
            <span class="day-num">${d}</span>
            <div class="day-tasks">${dayTasks.length > 0 ? dayTasks.length + ' Tasks' : ''}</div>
        `;
        cell.onclick = () => openDayDetail(year, month, d);
        grid.appendChild(cell);
    }
}

function changeMonth(dir) {
    state.calendarDate.setMonth(state.calendarDate.getMonth() + dir);
    renderCalendar();
}

function openDayDetail(year, month, day) {
    const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    const modal = document.getElementById('modal-container');
    document.getElementById('modal-title').textContent = `Day Detail: ${dateStr}`;

    const dayTasks = state.tasks.filter(t => t.creatorId === state.currentUser.id && t.created.startsWith(dateStr));

    let html = '<div class="hourly-breakdown" style="display:flex; flex-direction:column; gap:8px; max-height:400px; overflow-y:auto; padding:10px;">';
    for (let h = 0; h < 24; h++) {
        const hourStr = `${String(h).padStart(2, '0')}:00`;
        const task = dayTasks.find(t => t.time.startsWith(String(h).padStart(2, '0')));
        html += `
            <div style="display:flex; gap:15px; border-bottom:1px solid var(--border-color); padding-bottom:5px;">
                <span style="color:var(--text-secondary); width:50px;">${hourStr}</span>
                <span style="flex:1;">${task ? `<b>${task.title}</b> <span class="status-badge ${task.status}">${task.status}</span>` : '<span style="color:rgba(255,255,255,0.1);">-- No Tasks --</span>'}</span>
            </div>
        `;
    }
    html += '</div>';

    document.getElementById('modal-description').innerHTML = html;

    const actions = modal.querySelector('.modal-actions');
    actions.innerHTML = '<button onclick="document.getElementById(\'modal-container\').classList.add(\'hidden\')" class="btn-primary">Close</button>';

    modal.classList.remove('hidden');
}

// --- HISTORY LOGIC ---
function renderHistory() {
    const container = document.getElementById('history-list');
    const headerTitle = document.querySelector('#history-view h2');
    if (!container) return;
    container.innerHTML = '';

    let auditedTasks = [];
    if (state.mode === 'doing') {
        if (headerTitle) headerTitle.textContent = 'My Task History';
        auditedTasks = state.tasks.filter(t =>
            t.creatorId === state.currentUser.id && (t.status === 'completed' || t.status === 'failed' || t.status === 'partial')
        );
    } else {
        if (headerTitle) headerTitle.textContent = 'Partner Review History';
        auditedTasks = state.tasks.filter(t =>
            t.partnerId === state.currentUser.id && (t.status === 'completed' || t.status === 'failed' || t.status === 'partial')
        );
    }

    auditedTasks = auditedTasks.sort((a, b) => new Date(b.created) - new Date(a.created));

    if (auditedTasks.length === 0) {
        container.innerHTML = `<div class="empty-state">${state.mode === 'doing' ? 'No past tasks found.' : 'No partner history found.'}</div>`;
    } else {
        auditedTasks.forEach(task => {
            const card = createTaskCard(task, state.mode === 'doing');
            container.appendChild(card);
        });
    }
}


// --- CORE UTILITIES ---
function saveState() {
    localStorage.setItem('acc_users', JSON.stringify(state.users));
    localStorage.setItem('acc_current_user', JSON.stringify(state.currentUser));
    localStorage.setItem('acc_friendships', JSON.stringify(state.friendships));
    localStorage.setItem('acc_tasks', JSON.stringify(state.tasks));
    localStorage.setItem('acc_messages', JSON.stringify(state.messages));
    localStorage.setItem('acc_logs', JSON.stringify(state.logs));
}

function addLog(type, message, userId = null) {
    const entry = {
        id: Date.now(),
        type,
        message,
        userId: userId || (state.currentUser ? state.currentUser.id : 'system'),
        timestamp: new Date().toISOString()
    };
    state.logs.unshift(entry);
    if (state.logs.length > 100) state.logs.pop();
    saveState();
}

// --- AUTH LOGIC ---
async function handleSignup(e) {
    e.preventDefault();
    const username = document.getElementById('reg-username').value.trim();
    const firstName = document.getElementById('reg-first-name').value.trim();
    const lastName = document.getElementById('reg-last-name').value.trim();
    const password = document.getElementById('reg-password').value;

    if (state.users.find(u => u.username.toLowerCase() === username.toLowerCase())) {
        alert("Username already exists!");
        return;
    }

    const { hash, salt } = await SecurityManager.hashPassword(password);

    const newUser = {
        id: 'u_' + Date.now(),
        username,
        firstName,
        lastName,
        displayName: `${firstName} ${lastName}`,
        hash,
        salt,
        created: new Date().toISOString()
    };

    state.users.push(newUser);
    addLog('SECURITY', `New user registered: ${username}`, newUser.id);
    alert("Account created successfully! Please login.");
    showView('login');
}

async function handleLogin(e) {
    e.preventDefault();
    const username = document.getElementById('login-username').value.trim();
    const password = document.getElementById('login-password').value;

    const user = state.users.find(u => u.username.toLowerCase() === username.toLowerCase());
    if (!user) {
        addLog('WARNING', `Failed login attempt for unknown user: ${username}`);
        alert("Invalid username or password.");
        return;
    }

    const { hash } = await SecurityManager.hashPassword(password, user.salt);
    if (hash !== user.hash) {
        addLog('WARNING', `Failed login attempt for user: ${username}`, user.id);
        alert("Invalid username or password.");
        return;
    }

    // Pass MFA
    const code = SecurityManager.generateMFA();
    state.mfaSession = { userId: user.id, code };
    console.log(`[MFA SIMULATION] Code for ${username}: ${code}`);

    document.getElementById('mfa-prompt').textContent = `Enter the 6-digit code sent to ${username} (Simulation: ${code})`;
    showView('mfa');
}

function verifyMFA(e) {
    e.preventDefault();
    const entered = document.getElementById('mfa-code').value.trim();
    if (entered === state.mfaSession.code) {
        state.currentUser = state.users.find(u => u.id === state.mfaSession.userId);
        state.mfaSession = null;
        addLog('SECURITY', `User logged in: ${state.currentUser.username}`);
        initAppUI();
        showView('dashboard');
    } else {
        alert("Invalid MFA code!");
    }
}

function handleLogout() {
    addLog('SECURITY', `User logged out: ${state.currentUser.username}`);
    state.currentUser = null;
    saveState();
    location.reload();
}

// --- SOCIAL LOGIC ---
function sendFriendRequest(targetUsername) {
    const target = state.users.find(u => u.username.toLowerCase() === targetUsername.toLowerCase());
    if (!target) { alert("User not found!"); return; }
    if (target.id === state.currentUser.id) { alert("You can't partner with yourself!"); return; }

    const exists = state.friendships.find(f =>
        (f.user1 === state.currentUser.id && f.user2 === target.id) ||
        (f.user1 === target.id && f.user2 === state.currentUser.id)
    );
    if (exists) { alert("Already partners or request pending!"); return; }

    const friendship = {
        id: 'f_' + Date.now(),
        user1: state.currentUser.id,
        user2: target.id,
        status: 'pending',
        initiatedBy: state.currentUser.id
    };

    state.friendships.push(friendship);
    saveState();
    renderSocial();
}

function respondToRequest(id, accept) {
    const friend = state.friendships.find(f => f.id === id);
    if (!friend) return;

    if (accept) {
        friend.status = 'active';
        addLog('SOCIAL', `Partnership established between ${friend.user1} and ${friend.user2}`);
    } else {
        state.friendships = state.friendships.filter(f => f.id !== id);
    }
    saveState();
    renderSocial();
}

// --- TASK LOGIC ---
function renderDashboard() {
    const container = document.getElementById('dashboard-tasks');
    if (!container) return;
    container.innerHTML = '';

    const myTasks = state.tasks.filter(t => t.creatorId === state.currentUser.id && t.status === 'active');

    if (myTasks.length === 0) {
        container.innerHTML = '<div class="empty-state">No active tasks. Go to social to find a partner!</div>';
    } else {
        myTasks.forEach(task => {
            container.appendChild(createTaskCard(task, true));
        });
    }

    updateDashboardStats();
}

function updateDashboardStats() {
    const today = new Date().toISOString().split('T')[0];

    // IDs
    const elems = {
        completed: document.getElementById('stats-completed'),
        partial: document.getElementById('stats-partial'),
        failed: document.getElementById('stats-failed'),
        remaining: document.getElementById('stats-remaining'),
        pending: document.getElementById('stats-pending')
    };

    // Helper to set text
    const setVal = (key, val) => {
        if (elems[key]) elems[key].textContent = val;
    };

    // Filter tasks based on mode
    let relevantTasks = [];
    if (state.mode === 'doing') {
        relevantTasks = state.tasks.filter(t => t.creatorId === state.currentUser.id && t.created.startsWith(today));
    } else {
        relevantTasks = state.tasks.filter(t => t.partnerId === state.currentUser.id && t.created.startsWith(today));
    }

    // Calculate Counts
    const achieved = relevantTasks.filter(t => t.status === 'completed').length;
    const partial = relevantTasks.filter(t => t.status === 'partial').length;
    const failed = relevantTasks.filter(t => t.status === 'failed').length;

    // Remaining: Active tasks (not submitted yet)
    // Pending: Active tasks that ARE submitted (awaiting_review)
    // Note: My previous logic had 'active' as one bucket. I need to be precise.
    // 'active' = created, not submitted.
    // 'awaiting_review' = submitted.

    const remaining = relevantTasks.filter(t => t.status === 'active').length;
    const pending = relevantTasks.filter(t => t.status === 'awaiting_review').length;

    setVal('completed', achieved);
    setVal('partial', partial);
    setVal('failed', failed);
    setVal('remaining', remaining);
    setVal('pending', pending);
}

function handleTaskSubmit(e) {
    e.preventDefault();
    const partnerId = document.getElementById('task-partner-id').value;
    if (!partnerId) { alert("Please select a partner!"); return; }

    const newTask = {
        id: 't_' + Date.now(),
        creatorId: state.currentUser.id,
        partnerId: partnerId,
        title: document.getElementById('task-title').value,
        targetNo: document.getElementById('task-target').value,
        time: document.getElementById('task-time').value,
        amount: parseFloat(document.getElementById('task-amount').value),
        verification: document.getElementById('task-verification').value,
        status: 'active',
        created: new Date().toISOString()
    };

    state.tasks.push(newTask);
    saveState();
    addLog('INFO', `Created task: ${newTask.title}`);
    updateDashboardStats(); // Refresh stats immediately
    alert("Task created!");
    showView('dashboard');
}

function renderPartnerReviewList() {
    const container = document.getElementById('partner-review-list');
    if (!container) return;
    container.innerHTML = '';

    // Tasks where I am the partner and they are awaiting review
    const relevantTasks = state.tasks.filter(t => t.partnerId === state.currentUser.id && t.status === 'awaiting_review');

    if (relevantTasks.length === 0) {
        container.innerHTML = '<div class="empty-state">No pending reviews from your partners.</div>';
    } else {
        relevantTasks.forEach(task => container.appendChild(createTaskCard(task, false)));
    }
}

function createTaskCard(task, isOwnTask) {
    const card = document.createElement('div');
    card.className = 'task-card card';

    const partnerId = isOwnTask ? task.partnerId : task.creatorId;
    const partner = state.users.find(u => u.id === partnerId);

    card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:flex-start;">
            <h3>T${task.targetNo}: ${task.title}</h3>
            <span class="status-badge ${task.status}">${task.status.replace('_', ' ')}</span>
        </div>
        <p class="subtitle" style="margin-top:5px;">${isOwnTask ? 'Partner' : 'Doer'}: ${partner ? partner.displayName : 'Unknown'}</p>
        <div class="task-meta" style="display:flex; gap:15px; margin-top:15px; font-size:0.9rem; color:var(--text-secondary);">
            <span>🕘 ${task.time}</span>
            <span>💰 $${task.amount}</span>
        </div>
        <div class="task-actions" style="margin-top:20px;">
            ${isOwnTask && task.status === 'active' ?
            `<button onclick="submitTaskForReview('${task.id}')" class="btn-primary">Submit Proof</button>` :
            !isOwnTask && task.status === 'awaiting_review' ?
                `<button onclick="openReviewDialog('${task.id}')" class="btn-primary">Review Task</button>` :
                ''
        }
        </div>
    `;
    return card;
}

window.submitTaskForReview = (taskId) => {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    task.status = 'awaiting_review';
    saveState();
    addLog('INFO', `Task submitted for review: ${task.title}`);
    renderDashboard();
    alert("Task submitted to your partner! They will review your proof now.");
};

window.openReviewDialog = (taskId) => {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;

    const modal = document.getElementById('modal-container');
    document.getElementById('modal-title').textContent = `Evaluating: ${task.title}`;
    document.getElementById('modal-description').innerHTML = `
        <div style="background:rgba(0,0,0,0.3); padding:15px; border-radius:8px; border:1px solid var(--border-color); margin-bottom:20px;">
            <b>Proof Required:</b><br>${task.verification}
        </div>
        <p>Review the messaging tab to find any photos sent by the doer.</p>
    `;

    const actions = modal.querySelector('.modal-actions');
    actions.innerHTML = '';

    // Cancel
    const cancelBtn = document.createElement('button');
    cancelBtn.textContent = 'Cancel';
    cancelBtn.className = 'btn-secondary';
    cancelBtn.onclick = () => modal.classList.add('hidden');

    // Failed (Red X)
    const failBtn = document.createElement('button');
    failBtn.className = 'btn-danger';
    failBtn.innerHTML = '❌ Failed';
    failBtn.onclick = () => {
        const amt = prompt(`Enter penalty for total failure (Max $${task.amount}):`, task.amount);
        if (amt !== null) finishReview(taskId, 'failed', parseFloat(amt));
    };

    // Partial (Yellow Warning)
    const partialBtn = document.createElement('button');
    partialBtn.className = 'btn-secondary'; // Base style
    partialBtn.style.color = '#facc15';
    partialBtn.style.borderColor = '#facc15';
    partialBtn.innerHTML = '⚠️ Partial';
    partialBtn.onclick = () => {
        const amt = prompt(`Enter partial penalty (Max $${task.amount}):`, task.amount / 2);
        if (amt !== null) finishReview(taskId, 'partial', parseFloat(amt));
    };

    // Achieved (Green Check)
    const confirmBtn = document.createElement('button');
    confirmBtn.className = 'btn-primary';
    confirmBtn.innerHTML = '✅ Achieved ($0)';
    confirmBtn.onclick = () => finishReview(taskId, 'completed', 0);

    actions.appendChild(failBtn);
    actions.appendChild(partialBtn);
    actions.appendChild(cancelBtn);
    actions.appendChild(confirmBtn);

    modal.classList.remove('hidden');
};

function finishReview(taskId, status, penalty = 0) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;

    task.status = status; // 'completed', 'partial', 'failed'
    task.finalPenalty = penalty;

    addLog('SOCIAL', `Task review finished: ${task.title} (${task.status.toUpperCase()})`);
    saveState();
    document.getElementById('modal-container').classList.add('hidden');
    renderPartnerReviewList();
    updateDashboardStats();
    alert(`Task marked as ${status}!`);
}

// --- MESSAGING LOGIC ---
function renderMessaging() {
    const partnerList = document.getElementById('chat-partner-list');
    if (!partnerList) return;
    partnerList.innerHTML = '';

    const partners = state.friendships
        .filter(f => f.status === 'active')
        .map(f => {
            const otherId = f.user1 === state.currentUser.id ? f.user2 : f.user1;
            return state.users.find(u => u.id === otherId);
        });

    if (partners.length === 0) {
        partnerList.innerHTML = `
            <div style="padding:20px; text-align:center; color:var(--text-secondary);">
                <p>No active partners.</p>
                <button onclick="showView('social')" class="btn-primary" style="margin-top:10px;">Find Partners</button>
            </div>
        `;
    } else {
        partners.forEach(p => {
            if (!p) return;
            const el = document.createElement('div');
            el.className = `chat-user-item ${state.activeChatId === p.id ? 'active' : ''}`;
            el.innerHTML = `<b>${p.displayName}</b><br><small>@${p.username}</small>`;
            el.onclick = () => openChatWith(p.id);
            partnerList.appendChild(el);
        });
    }

    renderChatMessages();
}

function openChatWith(userId) {
    state.activeChatId = userId;
    const user = state.users.find(u => u.id === userId);

    document.getElementById('active-chat-name').textContent = user ? `Chat with ${user.displayName}` : 'Select a partner';
    document.getElementById('message-input').disabled = !user;
    document.getElementById('message-image').disabled = !user;
    document.getElementById('send-btn').disabled = !user;

    showView('messaging');
    renderMessaging();

    // Mobile Logic
    if (window.innerWidth <= 768) {
        document.querySelector('.messaging-layout').classList.add('mobile-chat-active');
        document.getElementById('chat-back-btn').classList.remove('hidden');
    }
}

window.closeMobileChat = () => {
    state.activeChatId = null;
    document.querySelector('.messaging-layout').classList.remove('mobile-chat-active');
    document.getElementById('chat-back-btn').classList.add('hidden');
    document.getElementById('active-chat-name').textContent = 'Select a partner to chat';
};

function renderChatMessages() {
    const container = document.getElementById('chat-messages');
    if (!container || !state.activeChatId) return;

    const relevantMessages = state.messages.filter(m =>
        (m.senderId === state.currentUser.id && m.receiverId === state.activeChatId) ||
        (m.senderId === state.activeChatId && m.receiverId === state.currentUser.id)
    ).sort((a, b) => a.timestamp - b.timestamp);

    if (relevantMessages.length === 0) {
        container.innerHTML = '<div class="empty-state">No messages yet. Say hi!</div>';
    } else {
        container.innerHTML = relevantMessages.map(m => `
            <div class="message ${m.senderId === state.currentUser.id ? 'sent' : 'received'}">
                ${m.text ? `<div>${m.text}</div>` : ''}
                ${m.image ? `<img src="${m.image}" style="max-width:100%; border-radius:8px; margin-top:5px;">` : ''}
                <div style="font-size:0.7rem; opacity:0.6; margin-top:5px; text-align:right;">
                    ${new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </div>
            </div>
        `).join('');
    }
    container.scrollTop = container.scrollHeight;
}

function sendMessage() {
    const input = document.getElementById('message-input');
    const imageInput = document.getElementById('message-image');
    const text = input.value.trim();

    if (!text && !imageInput.files[0]) return;

    const processMessage = (imageData = null) => {
        const msg = {
            id: 'm_' + Date.now(),
            senderId: state.currentUser.id,
            receiverId: state.activeChatId,
            text: text,
            image: imageData,
            timestamp: Date.now()
        };
        state.messages.push(msg);
        saveState();
        input.value = '';
        imageInput.value = '';
        renderChatMessages();
    };

    if (imageInput.files[0]) {
        const reader = new FileReader();
        reader.onload = (e) => processMessage(e.target.result);
        reader.readAsDataURL(imageInput.files[0]);
    } else {
        processMessage();
    }
}


// --- UI HELPERS ---
function setMode(mode) {
    state.mode = mode;

    // Toggle theme class
    document.body.classList.toggle('accountability-theme', mode === 'accountability');

    // Toggle buttons
    document.getElementById('mode-doing').classList.toggle('active', mode === 'doing');
    document.getElementById('mode-accountability').classList.toggle('active', mode === 'accountability');

    // Toggle nav bars
    document.getElementById('doing-nav').classList.toggle('hidden', mode !== 'doing');
    document.getElementById('accountability-nav').classList.toggle('hidden', mode !== 'accountability');

    // Determine target view
    // Doing-specific views: create-task, history (technically shared but context changes), calendar
    // Accountability-specific views: review-partner, social (partnerships)
    // Shared: dashboard, settings, messaging

    // Logic: If current view is valid in new mode, stay. Else switch to default.
    // Invalid in Doing: review-partner
    // Invalid in Accountability: create-task

    const view = state.currentView;
    if (mode === 'doing' && view === 'review-partner') {
        showView('dashboard');
    } else if (mode === 'accountability' && view === 'create-task') {
        showView('review-partner');
    } else {
        // Persist view, but re-render to update mode-specific content (stats, etc.)
        showView(view || 'dashboard');
    }
}

function showView(viewId) {
    document.querySelectorAll('.app-view').forEach(v => v.classList.add('hidden'));
    document.querySelectorAll('.nav-links li').forEach(l => l.classList.remove('active'));

    const activeView = document.getElementById(viewId + '-view');
    if (activeView) activeView.classList.remove('hidden');

    // Highlight nav using IDs first, then fallback to text matching
    const navItem = document.getElementById('nav-' + viewId);
    if (navItem) {
        navItem.classList.add('active');
    } else {
        const navItems = document.querySelectorAll('.nav-links li');
        navItems.forEach(item => {
            if (item.getAttribute('onclick')?.includes(`'${viewId}'`)) {
                item.classList.add('active');
            }
        });
    }

    state.currentView = viewId;

    if (viewId === 'dashboard') renderDashboard();
    if (viewId === 'social') renderSocial();
    if (viewId === 'review-partner') renderPartnerReviewList();
    if (viewId === 'calendar') renderCalendar();
    if (viewId === 'history') renderHistory();
    if (viewId === 'messaging') {
        renderMessaging();
        // Reset mobile view state when entering messaging (Show List)
        if (window.innerWidth <= 768) {
            document.querySelector('.messaging-layout').classList.remove('mobile-chat-active');
            document.getElementById('chat-back-btn').classList.add('hidden');
        }
    }
    if (viewId === 'settings') renderSettings();
}

function setupTaskForm() {
    const form = document.getElementById('task-form');
    // Remove existing listeners to prevent duplicates if re-initialized
    const newForm = form.cloneNode(true);
    form.parentNode.replaceChild(newForm, form);
    newForm.addEventListener('submit', handleTaskSubmit);
}

// --- SETTINGS LOGIC ---
function renderSettings() {
    if (!state.currentUser) return;

    // Populate form
    const fName = document.getElementById('set-first-name');
    const lName = document.getElementById('set-last-name');
    const uName = document.getElementById('set-username');

    if (fName) fName.value = state.currentUser.firstName || '';
    if (lName) lName.value = state.currentUser.lastName || '';
    if (uName) uName.value = state.currentUser.username || '';

    // Render logs
    const logContainer = document.getElementById('security-logs');
    if (logContainer) {
        logContainer.innerHTML = state.logs.map(log => `
            <div class="log-entry ${log.type.toLowerCase()}">
                <span class="log-time">[${new Date(log.timestamp).toLocaleTimeString()}]</span>
                <span class="log-msg">${log.message}</span>
            </div>
        `).join('');
    }
}

async function updateProfile(e) {
    e.preventDefault();
    if (!state.currentUser) return;

    const firstName = document.getElementById('set-first-name').value.trim();
    const lastName = document.getElementById('set-last-name').value.trim();
    const newPass = document.getElementById('set-new-password').value;

    state.currentUser.firstName = firstName;
    state.currentUser.lastName = lastName;
    state.currentUser.displayName = `${firstName} ${lastName}`;

    if (newPass) {
        const { hash, salt } = await SecurityManager.hashPassword(newPass);
        state.currentUser.hash = hash;
        state.currentUser.salt = salt;
        addLog('SECURITY', `Password changed for user: ${state.currentUser.username}`);
    }

    // Update in users array
    const idx = state.users.findIndex(u => u.id === state.currentUser.id);
    if (idx !== -1) {
        state.users[idx] = state.currentUser;
    }

    saveState();
    addLog('INFO', `Profile updated for user: ${state.currentUser.username}`);
    alert("Profile updated successfully!");

    // Refresh UI
    document.getElementById('user-display-name').textContent = state.currentUser.displayName;
    renderSettings();
}

function initAppUI() {
    if (!state.currentUser) {
        document.getElementById('auth-shell').classList.remove('hidden');
        document.getElementById('main-app').classList.add('hidden');
        showView('login');
    } else {
        document.getElementById('auth-shell').classList.add('hidden');
        document.getElementById('main-app').classList.remove('hidden');
        document.getElementById('user-display-name').textContent = state.currentUser.displayName;
        document.getElementById('user-username-tag').textContent = '@' + state.currentUser.username;

        // Populate Partner Dropdown
        const partnerSelect = document.getElementById('task-partner-id');
        if (partnerSelect) {
            partnerSelect.innerHTML = '<option value="">Select a Partner</option>';
            state.friendships.filter(f => f.status === 'active').forEach(f => {
                const otherId = f.user1 === state.currentUser.id ? f.user2 : f.user1;
                const otherUser = state.users.find(u => u.id === otherId);
                if (otherUser) {
                    partnerSelect.innerHTML += `<option value="${otherId}">${otherUser.displayName} (@${otherUser.username})</option>`;
                }
            });
        }

        setupTaskForm();
        setMode(state.mode); // Initialize based on current mode
        showView(state.currentView || 'dashboard'); // Ensure initial view is rendered and highlighted
    }
}

// --- BOOTSTRAP ---
document.addEventListener('DOMContentLoaded', () => {
    try {
        // Setup listeners
        document.getElementById('signup-form').addEventListener('submit', handleSignup);
        document.getElementById('login-form').addEventListener('submit', handleLogin);
        document.getElementById('mfa-form').addEventListener('submit', verifyMFA);
        document.getElementById('profile-form').addEventListener('submit', updateProfile);

        initAppUI();
    } catch (err) {
        console.error("Critical Init Error:", err);
        // Fallback UI to show error
        document.body.innerHTML = `<div style="color:red; padding:20px; text-align:center;">
            <h1>Application Error</h1>
            <p>${err.message}</p>
        </div>`;
    }
});

// Exposed globally for demo
window.SecurityManager = SecurityManager;
window.state = state;
window.handleLogout = handleLogout;
window.showView = showView;
window.setMode = setMode;
window.sendFriendRequest = () => {
    const val = document.getElementById('friend-search').value;
    if (val) {
        sendFriendRequest(val);
        document.getElementById('friend-search').value = '';
    }
};
window.respondToRequest = respondToRequest;
window.changeMonth = changeMonth;
window.sendMessage = sendMessage;
window.openChatWith = openChatWith;
window.viewPartnerTasks = (partnerId) => {
    // Show review view filtered for this partner? 
    // Actually current review shows all awaiting_review tasks where I am partner.
    showView('review-partner');
};

