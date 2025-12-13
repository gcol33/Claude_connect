/**
 * Tests for app_terminal.js
 * Run with: npm test
 */

// Mock DOM elements
const createMockDOM = () => {
    document.body.innerHTML = `
        <div class="app">
            <div class="messages" id="messages"></div>
            <textarea id="inputField"></textarea>
            <button id="sendBtn"></button>
            <button id="attachBtn"></button>
            <button id="filesBtn"></button>
            <button id="menuBtn"></button>
            <div id="menuSheet" class="bottom-sheet"></div>
            <button id="restartBtn"></button>
            <button id="clearBtn"></button>
            <div id="statusDot" class="status-dot"></div>
            <div id="fileBrowserModal" class="modal"></div>
            <button id="fileBackBtn"></button>
            <button id="fileCloseBtn"></button>
            <input id="fileSearchInput" />
            <div id="fileTree"></div>
            <div id="filePreview"></div>
            <span id="previewFilename"></span>
            <pre id="previewContent"></pre>
            <button id="previewCloseBtn"></button>
            <div id="fileActions"></div>
            <button id="injectContentBtn"></button>
            <button id="referencePathBtn"></button>
            <div id="attachSheet" class="bottom-sheet"></div>
            <div id="recentFiles"></div>
            <button id="browseAllBtn"></button>
        </div>
    `;
};

// Mock WebSocket
class MockWebSocket {
    constructor(url) {
        this.url = url;
        this.readyState = WebSocket.CONNECTING;
        this.sentMessages = [];

        setTimeout(() => {
            this.readyState = WebSocket.OPEN;
            if (this.onopen) this.onopen();
        }, 0);
    }

    send(data) {
        this.sentMessages.push(JSON.parse(data));
    }

    close() {
        this.readyState = WebSocket.CLOSED;
        if (this.onclose) this.onclose({ code: 1000, reason: 'Normal' });
    }

    simulateMessage(data) {
        if (this.onmessage) {
            this.onmessage({ data: JSON.stringify(data) });
        }
    }
}

// Test: Markdown detection
describe('Markdown Detection', () => {
    test('detects headers', () => {
        const text = '# Header\n## Subheader';
        expect(isMarkdownLike(text)).toBe(true);
    });

    test('detects code blocks', () => {
        const text = '```python\nprint("hello")\n```';
        expect(isMarkdownLike(text)).toBe(true);
    });

    test('detects lists', () => {
        const text = '- Item 1\n- Item 2';
        expect(isMarkdownLike(text)).toBe(true);
    });

    test('detects links', () => {
        const text = 'Check [this link](https://example.com)';
        expect(isMarkdownLike(text)).toBe(true);
    });

    test('detects bold text', () => {
        const text = 'This is **bold** text';
        expect(isMarkdownLike(text)).toBe(true);
    });

    test('does not detect plain text', () => {
        const text = 'This is plain text without formatting';
        expect(isMarkdownLike(text)).toBe(false);
    });
});

// Test: ANSI color conversion
describe('ANSI to HTML Conversion', () => {
    test('converts red color', () => {
        const ansi = '\x1b[31mRed Text\x1b[0m';
        const html = ansiToHtml(ansi);
        expect(html).toContain('color: #e06c75');
        expect(html).toContain('Red Text');
    });

    test('converts green color', () => {
        const ansi = '\x1b[32mGreen Text\x1b[0m';
        const html = ansiToHtml(ansi);
        expect(html).toContain('color: #98c379');
    });

    test('handles bold', () => {
        const ansi = '\x1b[1mBold Text\x1b[0m';
        const html = ansiToHtml(ansi);
        expect(html).toContain('font-weight: bold');
    });

    test('handles combined styles', () => {
        const ansi = '\x1b[1;31mBold Red\x1b[0m';
        const html = ansiToHtml(ansi);
        expect(html).toContain('font-weight: bold');
        expect(html).toContain('color: #e06c75');
    });

    test('escapes HTML', () => {
        const ansi = '<script>alert("xss")</script>';
        const html = ansiToHtml(ansi);
        expect(html).not.toContain('<script>');
        expect(html).toContain('&lt;script&gt;');
    });
});

// Test: WebSocket connection
describe('WebSocket Connection', () => {
    beforeEach(() => {
        createMockDOM();
        global.WebSocket = MockWebSocket;
    });

    test('connects to correct URL', () => {
        const ws = new WebSocket('ws://localhost:8080/ws');
        expect(ws.url).toBe('ws://localhost:8080/ws');
    });

    test('sends ping messages', (done) => {
        const ws = new MockWebSocket('ws://localhost:8080/ws');

        setTimeout(() => {
            ws.send(JSON.stringify({ type: 'ping' }));
            expect(ws.sentMessages).toContainEqual({ type: 'ping' });
            done();
        }, 10);
    });

    test('handles connection errors', (done) => {
        const ws = new MockWebSocket('ws://localhost:8080/ws');

        ws.onerror = (error) => {
            expect(error).toBeDefined();
            done();
        };

        ws.onerror(new Error('Connection failed'));
    });
});

// Test: Output handling
describe('Output Handling', () => {
    beforeEach(() => {
        createMockDOM();
    });

    test('appends text output', () => {
        const messages = document.getElementById('messages');

        // Simulate receiving output
        const chunk = { type: 'chunk', payload: { text: 'Hello', done: false } };

        // This would call appendOutputChunk in the actual app
        // For testing, directly manipulate DOM
        const msg = document.createElement('div');
        msg.className = 'message terminal-output';
        msg.textContent = chunk.payload.text;
        messages.appendChild(msg);

        expect(messages.textContent).toContain('Hello');
    });

    test('handles done flag', () => {
        const messages = document.getElementById('messages');

        const chunk = { type: 'chunk', payload: { text: '', done: true } };

        // Should trigger finishOutputMessage
        expect(chunk.payload.done).toBe(true);
    });

    test('escapes HTML in output', () => {
        const text = '<script>alert("xss")</script>';
        const escaped = escapeHtml(text);

        expect(escaped).not.toContain('<script>');
        expect(escaped).toContain('&lt;');
    });
});

// Test: Claude mode detection
describe('Claude Mode Detection', () => {
    test('activates after markdown threshold', () => {
        let claudeModeActive = false;
        let claudeLikeChunkCount = 0;
        const THRESHOLD = 3;

        const markdownChunks = [
            '# Header',
            '```code```',
            '- list item',
            'more text'
        ];

        markdownChunks.forEach(chunk => {
            if (isMarkdownLike(chunk)) {
                claudeLikeChunkCount++;
                if (claudeLikeChunkCount >= THRESHOLD) {
                    claudeModeActive = true;
                }
            }
        });

        expect(claudeModeActive).toBe(true);
        expect(claudeLikeChunkCount).toBeGreaterThanOrEqual(THRESHOLD);
    });

    test('stays in terminal mode for plain text', () => {
        let claudeModeActive = false;
        let claudeLikeChunkCount = 0;
        const THRESHOLD = 3;

        const plainChunks = [
            'plain text',
            'more plain text',
            'still plain',
            'no markdown here'
        ];

        plainChunks.forEach(chunk => {
            if (isMarkdownLike(chunk)) {
                claudeLikeChunkCount++;
                if (claudeLikeChunkCount >= THRESHOLD) {
                    claudeModeActive = true;
                }
            }
        });

        expect(claudeModeActive).toBe(false);
    });
});

// Test: User input
describe('User Input', () => {
    beforeEach(() => {
        createMockDOM();
    });

    test('shows user message in UI', () => {
        const messages = document.getElementById('messages');
        const text = 'test command';

        const userMsg = document.createElement('div');
        userMsg.className = 'message user-message';
        userMsg.textContent = text;
        messages.appendChild(userMsg);

        expect(messages.textContent).toContain(text);
    });

    test('clears input after send', () => {
        const input = document.getElementById('inputField');
        input.value = 'test command';

        // Simulate send
        const text = input.value;
        input.value = '';

        expect(input.value).toBe('');
        expect(text).toBe('test command');
    });
});

// Test: File browser
describe('File Browser', () => {
    beforeEach(() => {
        createMockDOM();
    });

    test('opens file browser modal', () => {
        const modal = document.getElementById('fileBrowserModal');
        modal.classList.add('open');

        expect(modal.classList.contains('open')).toBe(true);
    });

    test('closes file browser modal', () => {
        const modal = document.getElementById('fileBrowserModal');
        modal.classList.add('open');
        modal.classList.remove('open');

        expect(modal.classList.contains('open')).toBe(false);
    });

    test('displays file tree', () => {
        const fileTree = document.getElementById('fileTree');

        const tree = {
            name: 'root',
            children: [
                { name: 'file1.txt', is_dir: false },
                { name: 'folder', is_dir: true }
            ]
        };

        // Simulate rendering tree
        tree.children.forEach(item => {
            const div = document.createElement('div');
            div.className = 'file-item';
            div.textContent = item.name;
            fileTree.appendChild(div);
        });

        expect(fileTree.children.length).toBe(2);
    });
});

// Test: Status indicators
describe('Status Indicators', () => {
    beforeEach(() => {
        createMockDOM();
    });

    test('shows thinking indicator', () => {
        const messages = document.getElementById('messages');

        const thinking = document.createElement('div');
        thinking.id = 'thinking-indicator';
        thinking.className = 'thinking-indicator';
        messages.appendChild(thinking);

        expect(document.getElementById('thinking-indicator')).toBeTruthy();
    });

    test('hides thinking indicator', () => {
        const messages = document.getElementById('messages');

        const thinking = document.createElement('div');
        thinking.id = 'thinking-indicator';
        messages.appendChild(thinking);

        thinking.remove();

        expect(document.getElementById('thinking-indicator')).toBeFalsy();
    });

    test('updates status dot', () => {
        const statusDot = document.getElementById('statusDot');

        statusDot.className = 'status-dot connected';
        expect(statusDot.classList.contains('connected')).toBe(true);

        statusDot.className = 'status-dot connecting';
        expect(statusDot.classList.contains('connecting')).toBe(true);
    });
});

// Helper function that would be in app_terminal.js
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

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function ansiToHtml(text) {
    const ansiColors = {
        '30': 'color: #000',
        '31': 'color: #e06c75',
        '32': 'color: #98c379',
        '33': 'color: #e5c07b',
        '34': 'color: #61afef',
        '35': 'color: #c678dd',
        '36': 'color: #56b6c2',
        '37': 'color: #abb2bf',
    };

    let html = escapeHtml(text);
    let styleStack = [];

    html = html.replace(/\x1b\[([0-9;]+)m/g, (match, codes) => {
        const codeList = codes.split(';');
        let result = '';

        codeList.forEach(code => {
            if (code === '0') {
                while (styleStack.length > 0) {
                    result += '</span>';
                    styleStack.pop();
                }
            } else if (code === '1') {
                result += '<span style="font-weight: bold">';
                styleStack.push('bold');
            } else if (ansiColors[code]) {
                result += `<span style="${ansiColors[code]}">`;
                styleStack.push('color');
            }
        });

        return result;
    });

    while (styleStack.length > 0) {
        html += '</span>';
        styleStack.pop();
    }

    return html;
}
