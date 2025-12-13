/**
 * Claude Connect - Mobile-first web UI for Claude CLI
 */

(function() {
    'use strict';

    // ===================
    // Configuration
    // ===================
    const WS_RECONNECT_DELAY = 500;
    const WS_MAX_DELAY = 5000;
    const PING_INTERVAL = 5000; // Aggressive keepalive for mobile Safari

    
    // Markdown configuration additions (insert after Configuration section)

// Global state for wake lock and pending prompts
let wakeLock = null;
let pendingPrompt = null;

// Wake lock functions
async function requestWakeLock() {
    try {
        if ('wakeLock' in navigator) {
            wakeLock = await navigator.wakeLock.request('screen');
            console.log('[WakeLock] Acquired');
            wakeLock.addEventListener('release', () => {
                console.log('[WakeLock] Released');
            });
        }
    } catch (err) {
        console.log('[WakeLock] Failed:', err);
    }
}

function releaseWakeLock() {
    if (wakeLock) {
        wakeLock.release();
        wakeLock = null;
    }
}

// Configure marked for GFM
if (typeof marked !== 'undefined') {
    marked.setOptions({
        gfm: true,
        breaks: true,
        tables: true,
        pedantic: false,
        sanitize: false,
        smartLists: true,
        smartypants: true,
        highlight: function(code, lang) {
            if (lang && hljs.getLanguage(lang)) {
                try {
                    return hljs.highlight(code, { language: lang }).value;
                } catch (e) {}
            }
            return hljs.highlightAuto(code).value;
        }
    });
}

// Enhanced output handling
let outputBuffer = '';
let isClaudeResponding = false;
let currentMessageElement = null;
let renderTimer = null;

function isMarkdownLike(text) {
    // Heuristic to detect if text looks like markdown
    const markdownPatterns = [
        /^#{1,6}\s/m,          // Headers
        /```[\s\S]*?```/,      // Code blocks
        /^\s*[-*+]\s/m,        // Lists
        /^\s*\d+\.\s/m,        // Numbered lists
        /\[.*?\]\(.*?\)/,      // Links
        /\*\*.*?\*\*/,         // Bold
        /__.*?__/,             // Bold alt
        /\*.*?\*/,             // Italic
        /_.*?_/,               // Italic alt
        /^>/m,                 // Blockquotes
        /\|.*\|/m,             // Tables
    ];
    return markdownPatterns.some(pattern => pattern.test(text));
}

function renderMarkdownOutput(text) {
    try {
        const html = marked.parse(text);
        return html;
    } catch (e) {
        console.error('Markdown rendering error:', e);
        return escapeHtml(text);
    }
}

function highlightCodeBlocks(container) {
    if (typeof hljs !== 'undefined') {
        container.querySelectorAll('pre code:not(.hljs)').forEach((block) => {
            hljs.highlightElement(block);
            
            // Add copy button to code blocks
            const pre = block.parentElement;
            if (!pre.querySelector('.copy-btn')) {
                const copyBtn = document.createElement('button');
                copyBtn.className = 'copy-btn';
                copyBtn.innerHTML = `
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                    </svg>
                `;
                copyBtn.title = 'Copy code';
                copyBtn.addEventListener('click', () => {
                    navigator.clipboard.writeText(block.textContent);
                    copyBtn.classList.add('copied');
                    setTimeout(() => copyBtn.classList.remove('copied'), 2000);
                });
                pre.style.position = 'relative';
                pre.appendChild(copyBtn);
            }
        });
    }
}

function appendMarkdownChunk(text) {
    // Hide thinking indicator on first chunk
    hideThinkingIndicator();
    hideProgressBar();

    // Clear pending prompt - response received
    pendingPrompt = null;

    // Release wake lock
    releaseWakeLock();

    outputBuffer += text;

    // Debounce rendering for smooth streaming
    clearTimeout(renderTimer);
    renderTimer = setTimeout(() => {
        renderMarkdownBuffer();
    }, 100);
}

function renderMarkdownBuffer() {
    if (!currentMessageElement) {
        currentMessageElement = document.createElement('div');
        currentMessageElement.className = 'message claude-message';
        elements.messages.appendChild(currentMessageElement);
    }
    
    // Detect if output looks like markdown
    const useMarkdown = isMarkdownLike(outputBuffer);
    
    if (useMarkdown) {
        const html = renderMarkdownOutput(outputBuffer);
        currentMessageElement.innerHTML = html;
        highlightCodeBlocks(currentMessageElement);
    } else {
        // Raw output - preserve formatting
        currentMessageElement.innerHTML = `<pre class="raw-output">${escapeHtml(outputBuffer)}</pre>`;
    }
    
    scrollToBottom();
}

function showThinkingIndicator() {
    // Remove any existing thinking indicator
    hideThinkingIndicator();

    const thinking = document.createElement('div');
    thinking.className = 'thinking-indicator';
    thinking.id = 'thinking-indicator';
    thinking.innerHTML = `
        <div class="thinking-spinner"></div>
        <div class="thinking-text">
            <span>Claude is thinking</span><span class="thinking-dots"></span>
        </div>
    `;

    elements.messages.appendChild(thinking);
    scrollToBottom();
}

function hideThinkingIndicator() {
    const thinking = document.getElementById('thinking-indicator');
    if (thinking) {
        thinking.remove();
    }
}

function showProgressBar() {
    // Create progress bar if it doesn't exist
    let progressBar = document.getElementById('progress-bar');
    if (!progressBar) {
        progressBar = document.createElement('div');
        progressBar.id = 'progress-bar';
        progressBar.className = 'progress-bar';
        progressBar.innerHTML = '<div class="progress-bar-fill"></div>';
        document.querySelector('.app').prepend(progressBar);
    }
}

function hideProgressBar() {
    const progressBar = document.getElementById('progress-bar');
    if (progressBar) {
        // Fade out animation
        progressBar.style.opacity = '0';
        setTimeout(() => progressBar.remove(), 300);
    }
}

function finishMarkdownMessage() {
    // Hide indicators when message is complete
    hideThinkingIndicator();
    hideProgressBar();

    if (currentMessageElement && outputBuffer) {
        renderMarkdownBuffer();

        // Add timestamp and copy button
        const timestamp = document.createElement('div');
        timestamp.className = 'message-timestamp';
        timestamp.textContent = new Date().toLocaleTimeString();
        currentMessageElement.appendChild(timestamp);
        
        // Add copy full response button if it's markdown
        if (isMarkdownLike(outputBuffer)) {
            const copyBtn = document.createElement('button');
            copyBtn.className = 'message-copy-btn';
            copyBtn.title = 'Copy response';
            copyBtn.innerHTML = `
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                    <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                </svg>
            `;
            copyBtn.addEventListener('click', () => {
                navigator.clipboard.writeText(outputBuffer);
                copyBtn.classList.add('copied');
                setTimeout(() => copyBtn.classList.remove('copied'), 2000);
            });
            currentMessageElement.appendChild(copyBtn);
        }
    }
    
    outputBuffer = '';
    currentMessageElement = null;
    isClaudeResponding = false;
}


    // ===================
    // State
    // ===================
    let ws = null;
    let reconnectDelay = WS_RECONNECT_DELAY;
    let lastMessageId = 0;
    let pingTimer = null;
    let isConnected = false;

    // File browser state
    let currentPath = '';
    let selectedFile = null;
    let selectedFileContent = null;
    let recentFiles = [];
    let modifiedFiles = new Set();
    let pathHistory = [];

    // ===================
    // DOM Elements
    // ===================
    const elements = {
        // Main UI
        messages: document.getElementById('messages'),
        inputField: document.getElementById('inputField'),
        sendBtn: document.getElementById('sendBtn'),
        attachBtn: document.getElementById('attachBtn'),
        filesBtn: document.getElementById('filesBtn'),
        menuBtn: document.getElementById('menuBtn'),
        menuSheet: document.getElementById('menuSheet'),
        restartBtn: document.getElementById('restartBtn'),
        clearBtn: document.getElementById('clearBtn'),
        statusDot: document.getElementById('statusDot'),

        // File browser modal
        fileBrowserModal: document.getElementById('fileBrowserModal'),
        fileBackBtn: document.getElementById('fileBackBtn'),
        fileCloseBtn: document.getElementById('fileCloseBtn'),
        fileSearchInput: document.getElementById('fileSearchInput'),
        fileTree: document.getElementById('fileTree'),
        filePreview: document.getElementById('filePreview'),
        previewFilename: document.getElementById('previewFilename'),
        previewContent: document.getElementById('previewContent'),
        previewCloseBtn: document.getElementById('previewCloseBtn'),
        fileActions: document.getElementById('fileActions'),
        injectContentBtn: document.getElementById('injectContentBtn'),
        referencePathBtn: document.getElementById('referencePathBtn'),

        // Quick attach sheet
        attachSheet: document.getElementById('attachSheet'),
        recentFiles: document.getElementById('recentFiles'),
        browseAllBtn: document.getElementById('browseAllBtn'),
    };

    // ===================
    // WebSocket
    // ===================
    function connect() {
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${location.host}/ws`;

        console.log('Connecting to', wsUrl);
        setStatus('connecting');

        ws = new WebSocket(wsUrl);

        ws.onopen = () => {
            console.log('WebSocket connected');
            isConnected = true;
            reconnectDelay = WS_RECONNECT_DELAY;
            setStatus('connected');

            // Request missed messages
            send({ type: 'sync', payload: { since: lastMessageId } });

            // Start ping timer
            startPing();

            // Resend pending prompt if reconnected during thinking
            if (pendingPrompt) {
                console.log('[WS] Resending prompt after reconnect');
                send({ type: 'prompt', payload: { text: pendingPrompt } });
            }
        };

        ws.onclose = (event) => {
            console.log('WebSocket closed', event.code, event.reason);
            isConnected = false;
            setStatus('connecting');
            stopPing();
            releaseWakeLock();

            // Show error if unexpected close during thinking
            if (pendingPrompt && event.code !== 1000) {
                showError('Connection lost. Reconnecting...');
            }

            // Reconnect
            setTimeout(connect, reconnectDelay);
            reconnectDelay = Math.min(reconnectDelay * 1.5, WS_MAX_DELAY);
        };

        ws.onerror = (err) => {
            console.error('WebSocket error:', err);
        };

        ws.onmessage = (event) => {
            handleMessage(JSON.parse(event.data));
        };
    }

    function send(msg) {
        if (ws && ws.readyState === WebSocket.OPEN) {
            try {
                ws.send(JSON.stringify(msg));
                console.log('[WS] Sent:', msg.type);
            } catch (e) {
                console.error('[WS] Send failed:', e);
                showError('Failed to send message. Reconnecting...');
                connect();
            }
        } else {
            console.warn('[WS] Not connected, state:', ws ? ws.readyState : 'null');
            showError('Not connected. Please wait...');
            // Try to reconnect
            if (!ws || ws.readyState === WebSocket.CLOSED) {
                connect();
            }
        }
    }

    function showError(message) {
        const errorDiv = document.createElement('div');
        errorDiv.className = 'message error-message';
        errorDiv.textContent = message;
        elements.messages.appendChild(errorDiv);
        scrollToBottom();

        // Auto-remove after 5 seconds
        setTimeout(() => errorDiv.remove(), 5000);
    }

    function startPing() {
        stopPing();
        pingTimer = setInterval(() => {
            send({ type: 'ping' });
        }, PING_INTERVAL);
    }

    function stopPing() {
        if (pingTimer) {
            clearInterval(pingTimer);
            pingTimer = null;
        }
    }

    // ===================
    // Message Handling
    // ===================
    function handleMessage(msg) {
        switch (msg.type) {
            case 'chunk':
                const payload = msg.payload;
                if (payload.done) {
                    finishMarkdownMessage();
                } else {
                    appendMarkdownChunk(payload.text);
                }
                if (msg.id) lastMessageId = msg.id;
                break;

            case 'status_log':
                // Terminal-style status messages
                showStatusLog(msg.payload.text);
                if (msg.id) lastMessageId = msg.id;
                break;

            case 'status':
                handleStatus(msg.payload);
                break;

            case 'pong':
                // Connection alive
                break;

            case 'file_tree':
                handleFileTree(msg.payload);
                break;

            case 'file_content':
                handleFileContent(msg.payload);
                break;

            case 'file_change':
                handleFileChange(msg.payload);
                break;

            case 'search_results':
                handleSearchResults(msg.payload);
                break;

            default:
                console.log('Unknown message type:', msg.type);
        }
    }

    function handleStatus(payload) {
        const status = payload.claude;
        console.log('Claude status:', status);

        if (status === 'dead') {
            setStatus('dead');
        } else if (status === 'running') {
            setStatus('connected');
        }
    }

    // ===================
    // UI Updates
    // ===================
    function setStatus(status) {
        elements.statusDot.className = 'status-dot ' + status;
    }

    function appendOutput(text) {
        // Remove welcome message if present
        const welcome = elements.messages.querySelector('.welcome-message');
        if (welcome) {
            welcome.remove();
        }

        // Get or create output container
        let output = elements.messages.querySelector('.output');
        if (!output) {
            output = document.createElement('div');
            output.className = 'output';
            elements.messages.appendChild(output);
        }

        // Append text
        output.textContent += text;

        // Auto-scroll to bottom
        scrollToBottom();
    }

    function showStatusLog(text) {
        // Remove welcome message if present
        const welcome = elements.messages.querySelector('.welcome-message');
        if (welcome) {
            welcome.remove();
        }

        // Create terminal-style status log entry
        const logEntry = document.createElement('div');
        logEntry.className = 'status-log';
        logEntry.textContent = text;
        elements.messages.appendChild(logEntry);
        scrollToBottom();
    }

    function showUserInput(text) {
        const welcome = elements.messages.querySelector('.welcome-message');
        if (welcome) {
            welcome.remove();
        }

        // Finish any pending Claude message
        if (currentMessageElement && outputBuffer) {
            finishMarkdownMessage();
        }

        // Add user message
        const userMsg = document.createElement('div');
        userMsg.className = 'message user-message';
        userMsg.innerHTML = `<div class="message-content">${escapeHtml(text)}</div>`;
        
        const timestamp = document.createElement('div');
        timestamp.className = 'message-timestamp';
        timestamp.textContent = new Date().toLocaleTimeString();
        userMsg.appendChild(timestamp);
        
        elements.messages.appendChild(userMsg);
        scrollToBottom();
    }

    function scrollToBottom() {
        elements.messages.scrollTop = elements.messages.scrollHeight;
    }

    function clearDisplay() {
        elements.messages.innerHTML = `
            <div class="welcome-message">
                <p>Display cleared</p>
                <p class="hint">Claude session is still active</p>
            </div>
        `;
    }

    // ===================
    // Input Handling
    // ===================
    function sendPrompt() {
        const text = elements.inputField.value.trim();
        if (!text) return;

        showUserInput(text);

        // Store prompt in case connection drops
        pendingPrompt = text;

        send({ type: 'prompt', payload: { text } });

        // Show thinking indicator and progress bar
        showThinkingIndicator();
        showProgressBar();

        // Keep screen awake during thinking
        requestWakeLock();

        elements.inputField.value = '';
        autoResizeInput();
    }

    function sendKey(key) {
        send({ type: 'key', payload: { key } });

        // Haptic feedback
        if (navigator.vibrate) {
            navigator.vibrate(10);
        }
    }

    function autoResizeInput() {
        const el = elements.inputField;
        el.style.height = 'auto';
        el.style.height = Math.min(el.scrollHeight, 120) + 'px';
    }

    // ===================
    // Control Strip
    // ===================
    let repeatTimer = null;

    function startRepeat(key) {
        sendKey(key);
        repeatTimer = setInterval(() => sendKey(key), 100);
    }

    function stopRepeat() {
        if (repeatTimer) {
            clearInterval(repeatTimer);
            repeatTimer = null;
        }
    }

    function setupControlStrip() {
        const buttons = document.querySelectorAll('.ctrl-btn');

        buttons.forEach(btn => {
            const key = btn.dataset.key;

            // Handle long-press for ESC -> CTRL_C
            if (key === 'ESC') {
                let pressTimer = null;
                let didLongPress = false;

                btn.addEventListener('touchstart', (e) => {
                    e.preventDefault();
                    didLongPress = false;
                    pressTimer = setTimeout(() => {
                        didLongPress = true;
                        sendKey('CTRL_C');
                    }, 500);
                });

                btn.addEventListener('touchend', () => {
                    clearTimeout(pressTimer);
                    if (!didLongPress) {
                        sendKey('ESC');
                    }
                });

                btn.addEventListener('touchcancel', () => {
                    clearTimeout(pressTimer);
                });

                return;
            }

            // Repeating keys (arrows)
            if (key === 'UP' || key === 'DOWN') {
                btn.addEventListener('touchstart', (e) => {
                    e.preventDefault();
                    startRepeat(key);
                });
                btn.addEventListener('touchend', stopRepeat);
                btn.addEventListener('touchcancel', stopRepeat);
                return;
            }

            // Normal keys
            btn.addEventListener('touchstart', (e) => {
                e.preventDefault();
                sendKey(key);
            });
        });
    }

    // ===================
    // Bottom Sheet
    // ===================
    function openSheet(sheet) {
        sheet.classList.add('open');
    }

    function closeSheet(sheet) {
        sheet.classList.remove('open');
    }

    function setupBottomSheets() {
        // Menu sheet
        elements.menuBtn.addEventListener('click', () => {
            openSheet(elements.menuSheet);
        });

        elements.menuSheet.querySelector('.sheet-backdrop').addEventListener('click', () => {
            closeSheet(elements.menuSheet);
        });

        elements.restartBtn.addEventListener('click', () => {
            send({ type: 'restart' });
            closeSheet(elements.menuSheet);
        });

        elements.clearBtn.addEventListener('click', () => {
            clearDisplay();
            closeSheet(elements.menuSheet);
        });

        // Attach sheet
        elements.attachSheet.querySelector('.sheet-backdrop').addEventListener('click', () => {
            closeSheet(elements.attachSheet);
        });

        elements.browseAllBtn.addEventListener('click', () => {
            closeSheet(elements.attachSheet);
            openFileBrowser();
        });
    }

    // ===================
    // File Browser
    // ===================
    function openFileBrowser() {
        elements.fileBrowserModal.classList.add('open');
        currentPath = '';
        pathHistory = [];
        requestFileTree('');
    }

    function closeFileBrowser() {
        elements.fileBrowserModal.classList.remove('open');
        selectedFile = null;
        selectedFileContent = null;
        hideFilePreview();
    }

    function requestFileTree(path) {
        elements.fileTree.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
        send({ type: 'get_files', payload: { path, depth: 2 } });
    }

    function requestFileContent(path) {
        send({ type: 'get_file_content', payload: { path } });
    }

    function handleFileTree(payload) {
        if (payload.error) {
            elements.fileTree.innerHTML = `<div class="empty-state">${payload.error}</div>`;
            return;
        }

        const tree = payload.tree;
        elements.fileTree.innerHTML = '';
        renderTree(tree.children || [], elements.fileTree, 0);
    }

    function renderTree(items, container, depth) {
        items.forEach(item => {
            const itemEl = document.createElement('div');
            itemEl.className = 'file-item' + (item.modified ? ' modified' : '');
            itemEl.style.paddingLeft = (16 + depth * 20) + 'px';
            itemEl.dataset.path = item.path;
            itemEl.dataset.isDir = item.is_dir;

            // Icon
            const iconSvg = item.is_dir
                ? '<svg class="file-icon folder" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>'
                : '<svg class="file-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>';

            itemEl.innerHTML = `
                ${iconSvg}
                <span class="file-name">${escapeHtml(item.name)}</span>
                ${item.modified ? '<span class="file-modified"></span>' : ''}
                ${item.is_dir ? '<svg class="file-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg>' : ''}
            `;

            itemEl.addEventListener('click', () => handleFileItemClick(item, itemEl));
            container.appendChild(itemEl);

            // Children container for folders
            if (item.is_dir && item.children && item.children.length > 0) {
                const childContainer = document.createElement('div');
                childContainer.className = 'file-children';
                container.appendChild(childContainer);
                renderTree(item.children, childContainer, depth + 1);
            }
        });
    }

    function handleFileItemClick(item, itemEl) {
        if (item.is_dir) {
            // Toggle folder expansion
            itemEl.classList.toggle('expanded');

            // If expanding and no children loaded yet, fetch them
            const childContainer = itemEl.nextElementSibling;
            if (itemEl.classList.contains('expanded') && childContainer && !childContainer.hasChildNodes()) {
                // Could fetch deeper tree here if needed
            }
        } else {
            // Select file
            selectFile(item, itemEl);
        }
    }

    function selectFile(item, itemEl) {
        // Deselect previous
        const prevSelected = elements.fileTree.querySelector('.file-item.selected');
        if (prevSelected) {
            prevSelected.classList.remove('selected');
        }

        // Select new
        itemEl.classList.add('selected');
        selectedFile = item;

        // Request file content
        requestFileContent(item.path);

        // Add to recent files
        addToRecentFiles(item);
    }

    function handleFileContent(payload) {
        if (payload.error) {
            elements.previewFilename.textContent = 'Error';
            elements.previewContent.textContent = payload.error;
            showFilePreview();
            return;
        }

        selectedFileContent = payload.content;
        elements.previewFilename.textContent = payload.name;
        elements.previewContent.textContent = payload.content;
        showFilePreview();
    }

    function showFilePreview() {
        elements.filePreview.classList.add('visible');
        elements.fileActions.classList.add('visible');
    }

    function hideFilePreview() {
        elements.filePreview.classList.remove('visible');
        elements.fileActions.classList.remove('visible');
        selectedFile = null;
        selectedFileContent = null;
    }

    function handleFileChange(payload) {
        const { path, change } = payload;

        if (change === 'modified' || change === 'created') {
            modifiedFiles.add(path);
        } else if (change === 'deleted') {
            modifiedFiles.delete(path);
        }

        // Update UI if file browser is open
        if (elements.fileBrowserModal.classList.contains('open')) {
            const fileItem = elements.fileTree.querySelector(`[data-path="${path}"]`);
            if (fileItem) {
                if (modifiedFiles.has(path)) {
                    fileItem.classList.add('modified');
                    // Add modified dot if not present
                    if (!fileItem.querySelector('.file-modified')) {
                        const dot = document.createElement('span');
                        dot.className = 'file-modified';
                        fileItem.querySelector('.file-name').after(dot);
                    }
                } else {
                    fileItem.classList.remove('modified');
                    const dot = fileItem.querySelector('.file-modified');
                    if (dot) dot.remove();
                }
            }
        }
    }

    function handleSearchResults(payload) {
        const { results, query } = payload;

        if (results.length === 0) {
            elements.fileTree.innerHTML = '<div class="empty-state">No files found</div>';
            return;
        }

        elements.fileTree.innerHTML = '';
        results.forEach(item => {
            const itemEl = document.createElement('div');
            itemEl.className = 'file-item';
            itemEl.dataset.path = item.path;
            itemEl.dataset.isDir = item.is_dir;

            const iconSvg = item.is_dir
                ? '<svg class="file-icon folder" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>'
                : '<svg class="file-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>';

            itemEl.innerHTML = `
                ${iconSvg}
                <span class="file-name">${escapeHtml(item.path)}</span>
            `;

            itemEl.addEventListener('click', () => {
                if (!item.is_dir) {
                    selectFile(item, itemEl);
                }
            });

            elements.fileTree.appendChild(itemEl);
        });
    }

    // ===================
    // Recent Files
    // ===================
    function addToRecentFiles(file) {
        // Remove if already in list
        recentFiles = recentFiles.filter(f => f.path !== file.path);

        // Add to front
        recentFiles.unshift(file);

        // Keep only last 10
        recentFiles = recentFiles.slice(0, 10);

        // Update UI
        updateRecentFilesUI();
    }

    function updateRecentFilesUI() {
        if (recentFiles.length === 0) {
            elements.recentFiles.innerHTML = '<p class="empty-state">No recent files</p>';
            return;
        }

        elements.recentFiles.innerHTML = '';
        recentFiles.forEach(file => {
            const itemEl = document.createElement('div');
            itemEl.className = 'recent-file-item';
            itemEl.innerHTML = `
                <svg class="file-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                    <polyline points="14 2 14 8 20 8"/>
                </svg>
                <span class="file-name">${escapeHtml(file.name)}</span>
            `;

            itemEl.addEventListener('click', () => {
                closeSheet(elements.attachSheet);
                insertReference(file.path);
            });

            elements.recentFiles.appendChild(itemEl);
        });
    }

    // ===================
    // File Actions
    // ===================
    function injectContent() {
        if (!selectedFileContent) return;

        const currentText = elements.inputField.value;
        const newText = currentText + (currentText ? '\n\n' : '') +
            '```\n' + selectedFileContent + '\n```';

        elements.inputField.value = newText;
        autoResizeInput();
        closeFileBrowser();
    }

    function insertReference(path) {
        const filePath = path || (selectedFile ? selectedFile.path : null);
        if (!filePath) return;

        const currentText = elements.inputField.value;
        const reference = `@file:${filePath}`;
        const newText = currentText + (currentText ? ' ' : '') + reference;

        elements.inputField.value = newText;
        autoResizeInput();
        closeFileBrowser();
    }

    // ===================
    // Keyboard Handling (iOS)
    // ===================
    function setupKeyboardHandling() {
        const visualViewport = window.visualViewport;
        if (!visualViewport) return;

        function handleViewportChange() {
            const keyboardHeight = window.innerHeight - visualViewport.height;

            if (keyboardHeight > 100) {
                document.body.classList.add('keyboard-open');
                // Scroll to keep input visible
                setTimeout(scrollToBottom, 100);
            } else {
                document.body.classList.remove('keyboard-open');
            }
        }

        visualViewport.addEventListener('resize', handleViewportChange);
        visualViewport.addEventListener('scroll', handleViewportChange);
    }

    // ===================
    // Visibility & Reconnection
    // ===================
    function setupVisibilityHandling() {
        document.addEventListener('visibilitychange', () => {
            if (document.visibilityState === 'visible') {
                // Page became visible, ensure connection
                if (!isConnected && ws && ws.readyState !== WebSocket.CONNECTING) {
                    console.log('Page visible, reconnecting...');
                    connect();
                }
            }
        });

        window.addEventListener('focus', () => {
            if (isConnected) {
                // Verify connection is alive
                send({ type: 'ping' });
            }
        });
    }

    // ===================
    // Event Listeners
    // ===================
    function setupEventListeners() {
        // Send button
        elements.sendBtn.addEventListener('click', sendPrompt);

        // Enter key in input (Shift+Enter for newline)
        elements.inputField.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendPrompt();
            }
        });

        // Auto-resize input
        elements.inputField.addEventListener('input', autoResizeInput);

        // Files button
        elements.filesBtn.addEventListener('click', openFileBrowser);

        // Attach button
        elements.attachBtn.addEventListener('click', () => {
            openSheet(elements.attachSheet);
        });

        // File browser controls
        elements.fileCloseBtn.addEventListener('click', closeFileBrowser);

        elements.fileBackBtn.addEventListener('click', () => {
            if (pathHistory.length > 0) {
                currentPath = pathHistory.pop();
                requestFileTree(currentPath);
            } else {
                closeFileBrowser();
            }
        });

        elements.previewCloseBtn.addEventListener('click', hideFilePreview);

        elements.injectContentBtn.addEventListener('click', injectContent);
        elements.referencePathBtn.addEventListener('click', () => insertReference());

        // File search
        let searchTimeout = null;
        elements.fileSearchInput.addEventListener('input', (e) => {
            const query = e.target.value.trim();

            clearTimeout(searchTimeout);

            if (query.length === 0) {
                requestFileTree(currentPath);
                return;
            }

            if (query.length >= 2) {
                searchTimeout = setTimeout(() => {
                    send({ type: 'search_files', payload: { query, path: currentPath } });
                }, 300);
            }
        });
    }

    // ===================
    // Utilities
    // ===================
    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    // ===================
    // Initialize
    // ===================
    function init() {
        console.log('Claude Connect initializing...');

        setupEventListeners();
        setupControlStrip();
        setupBottomSheets();
        setupKeyboardHandling();
        setupVisibilityHandling();

        // Connect to WebSocket
        connect();

        console.log('Claude Connect ready');
    }

    // Start when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
