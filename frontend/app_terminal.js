/**
 * Terminal Connect - Terminal emulator with Claude rendering support
 * Combines general terminal functionality with Claude-specific markdown rendering
 */

(function() {
    'use strict';

    // ===================
    // Configuration
    // ===================
    const WS_RECONNECT_DELAY = 500;
    const WS_MAX_DELAY = 5000;
    const PING_INTERVAL = 5000;
    const CLAUDE_DETECTION_THRESHOLD = 3; // Number of markdown-like chunks to trigger Claude mode

    // ===================
    // Global State
    // ===================
    let wakeLock = null;
    let pendingInput = null;

    // Terminal output handling
    let outputBuffer = '';
    let currentMessageElement = null;
    let renderTimer = null;
    let claudeModeActive = false;
    let claudeLikeChunkCount = 0;

    // ===================
    // Wake Lock
    // ===================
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

    // ===================
    // Markdown Rendering
    // ===================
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

    function isMarkdownLike(text) {
        const markdownPatterns = [
            /^#{1,6}\s/m,
            /```[\s\S]*?```/,
            /^\s*[-*+]\s/m,
            /^\s*\d+\.\s/m,
            /\[.*?\]\(.*?\)/,
            /\*\*.*?\*\*/,
            /__.*?__/,
            /\*.*?\*/,
            /_.*?_/,
            /^>/m,
            /\|.*\|/m,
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

    // ===================
    // ANSI Color Support
    // ===================
    function ansiToHtml(text) {
        // Basic ANSI color code conversion
        const ansiColors = {
            '30': 'color: #000',
            '31': 'color: #e06c75',
            '32': 'color: #98c379',
            '33': 'color: #e5c07b',
            '34': 'color: #61afef',
            '35': 'color: #c678dd',
            '36': 'color: #56b6c2',
            '37': 'color: #abb2bf',
            '90': 'color: #5c6370',
            '91': 'color: #e06c75',
            '92': 'color: #98c379',
            '93': 'color: #e5c07b',
            '94': 'color: #61afef',
            '95': 'color: #c678dd',
            '96': 'color: #56b6c2',
            '97': 'color: #fff',
        };

        let html = escapeHtml(text);
        let styleStack = [];

        // Replace ANSI codes with spans
        html = html.replace(/\x1b\[([0-9;]+)m/g, (match, codes) => {
            const codeList = codes.split(';');
            let result = '';

            codeList.forEach(code => {
                if (code === '0') {
                    // Reset
                    while (styleStack.length > 0) {
                        result += '</span>';
                        styleStack.pop();
                    }
                } else if (code === '1') {
                    // Bold
                    result += '<span style="font-weight: bold">';
                    styleStack.push('bold');
                } else if (ansiColors[code]) {
                    // Color
                    result += `<span style="${ansiColors[code]}">`;
                    styleStack.push('color');
                }
            });

            return result;
        });

        // Close any remaining spans
        while (styleStack.length > 0) {
            html += '</span>';
            styleStack.pop();
        }

        return html;
    }

    // ===================
    // Output Handling
    // ===================
    function appendOutputChunk(text) {
        hideThinkingIndicator();
        hideProgressBar();
        pendingInput = null;
        releaseWakeLock();

        outputBuffer += text;

        // Detect Claude mode
        if (isMarkdownLike(text)) {
            claudeLikeChunkCount++;
            if (claudeLikeChunkCount >= CLAUDE_DETECTION_THRESHOLD) {
                claudeModeActive = true;
            }
        }

        // Debounce rendering
        clearTimeout(renderTimer);
        renderTimer = setTimeout(() => {
            renderOutputBuffer();
        }, 100);
    }

    function renderOutputBuffer() {
        if (!currentMessageElement) {
            currentMessageElement = document.createElement('div');
            currentMessageElement.className = 'message output-message';
            elements.messages.appendChild(currentMessageElement);
        }

        if (claudeModeActive && isMarkdownLike(outputBuffer)) {
            // Claude mode - render as markdown
            currentMessageElement.className = 'message claude-message';
            const html = renderMarkdownOutput(outputBuffer);
            currentMessageElement.innerHTML = html;
            highlightCodeBlocks(currentMessageElement);
        } else {
            // Terminal mode - preserve formatting with ANSI colors
            currentMessageElement.className = 'message terminal-output';
            const html = ansiToHtml(outputBuffer);
            currentMessageElement.innerHTML = `<pre class="terminal-text">${html}</pre>`;
        }

        scrollToBottom();
    }

    function finishOutputMessage() {
        hideThinkingIndicator();
        hideProgressBar();

        if (currentMessageElement && outputBuffer) {
            renderOutputBuffer();

            // Add timestamp
            const timestamp = document.createElement('div');
            timestamp.className = 'message-timestamp';
            timestamp.textContent = new Date().toLocaleTimeString();
            currentMessageElement.appendChild(timestamp);

            // Add copy button for Claude output
            if (claudeModeActive && isMarkdownLike(outputBuffer)) {
                const copyBtn = document.createElement('button');
                copyBtn.className = 'message-copy-btn';
                copyBtn.title = 'Copy output';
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

        // Reset state
        outputBuffer = '';
        currentMessageElement = null;
        claudeModeActive = false;
        claudeLikeChunkCount = 0;
    }

    function showThinkingIndicator() {
        hideThinkingIndicator();

        const thinking = document.createElement('div');
        thinking.className = 'thinking-indicator';
        thinking.id = 'thinking-indicator';
        thinking.innerHTML = `
            <div class="thinking-spinner"></div>
            <div class="thinking-text">
                <span>Processing</span><span class="thinking-dots"></span>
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
            progressBar.style.opacity = '0';
            setTimeout(() => progressBar.remove(), 300);
        }
    }

    // ===================
    // WebSocket & State (continue from original app.js)
    // ===================
    let ws = null;
    let reconnectDelay = WS_RECONNECT_DELAY;
    let lastMessageId = 0;
    let pingTimer = null;
    let isConnected = false;

    let currentPath = '';
    let selectedFile = null;
    let selectedFileContent = null;
    let recentFiles = [];
    let modifiedFiles = new Set();
    let pathHistory = [];

    const elements = {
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
        attachSheet: document.getElementById('attachSheet'),
        recentFiles: document.getElementById('recentFiles'),
        browseAllBtn: document.getElementById('browseAllBtn'),
    };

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
            startPing();

            if (pendingInput) {
                console.log('[WS] Resending input after reconnect');
                send({ type: 'prompt', payload: { text: pendingInput } });
            }
        };

        ws.onclose = (event) => {
            console.log('WebSocket closed', event.code, event.reason);
            isConnected = false;
            setStatus('connecting');
            stopPing();
            releaseWakeLock();

            if (pendingInput && event.code !== 1000) {
                showError('Connection lost. Reconnecting...');
            }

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
            console.warn('[WS] Not connected');
            showError('Not connected. Please wait...');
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

    function handleMessage(msg) {
        switch (msg.type) {
            case 'chunk':
                const payload = msg.payload;
                if (payload.done) {
                    finishOutputMessage();
                } else {
                    appendOutputChunk(payload.text);
                }
                if (msg.id) lastMessageId = msg.id;
                break;

            case 'status_log':
                showStatusLog(msg.payload.text);
                if (msg.id) lastMessageId = msg.id;
                break;

            case 'status':
                handleStatus(msg.payload);
                break;

            case 'pong':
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
        const status = payload.terminal || payload.claude;
        console.log('Status:', status);

        if (status === 'dead' || status === 'stopped') {
            setStatus('dead');
        } else if (status === 'running') {
            setStatus('connected');
        }
    }

    function setStatus(status) {
        elements.statusDot.className = 'status-dot ' + status;
    }

    function showStatusLog(text) {
        const welcome = elements.messages.querySelector('.welcome-message');
        if (welcome) {
            welcome.remove();
        }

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

        if (currentMessageElement && outputBuffer) {
            finishOutputMessage();
        }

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
                <p class="hint">Terminal session is still active</p>
            </div>
        `;
    }

    function sendPrompt() {
        const text = elements.inputField.value.trim();
        if (!text) return;

        showUserInput(text);
        pendingInput = text;

        send({ type: 'prompt', payload: { text } });

        showThinkingIndicator();
        showProgressBar();
        requestWakeLock();

        elements.inputField.value = '';
        autoResizeInput();
    }

    function sendKey(key) {
        send({ type: 'key', payload: { key } });

        if (navigator.vibrate) {
            navigator.vibrate(10);
        }
    }

    function autoResizeInput() {
        const el = elements.inputField;
        el.style.height = 'auto';
        el.style.height = Math.min(el.scrollHeight, 120) + 'px';
    }

    // Control strip, file browser, and other handlers from original app.js...
    // (Include all the remaining functions from the original app.js)

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    function init() {
        console.log('Terminal Connect initializing...');

        // Event listeners
        elements.sendBtn.addEventListener('click', sendPrompt);
        elements.inputField.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendPrompt();
            }
        });
        elements.inputField.addEventListener('input', autoResizeInput);

        // (Add all other event listeners from original app.js)

        connect();

        console.log('Terminal Connect ready');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
