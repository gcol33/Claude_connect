/**
 * Tests of the behaviour that core.js gives to every mode
 */

const { startClient } = require('./harness');

const TREE = {
    name: 'root', path: '', is_dir: true, children: [
        {
            name: 'src', path: 'src', is_dir: true, children: [
                { name: 'a "b".py', path: 'src/a "b".py', is_dir: false }
            ]
        },
        { name: '<b>.txt', path: '<b>.txt', is_dir: false, modified: true }
    ]
};

describe.each(['app.js', 'app_terminal.js'])('%s', (script) => {
    let client;
    beforeEach(() => { client = startClient(script); });
    afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks(); });

    const fileItem = (path) =>
        Array.from(document.querySelectorAll('.file-item')).find(el => el.dataset.path === path);

    describe('connection', () => {
        test('connects to the server of the page and shows it', () => {
            expect(client.socket.url).toBe('ws://localhost/ws');
            expect(client.$('#statusDot').className).toBe('status-dot connected');
        });

        test('pings while connected', () => {
            jest.advanceTimersByTime(15000);
            expect(client.sent('ping')).toHaveLength(3);
        });

        test('reconnects after a drop and sends the unanswered prompt again', () => {
            client.type('hello');
            client.socket.drop();
            expect(client.$('#statusDot').className).toBe('status-dot connecting');
            expect(client.messages('error-message')).toHaveLength(1);

            jest.advanceTimersByTime(600);
            expect(client.sockets).toHaveLength(2);
            client.socket.open();
            expect(client.sent('prompt')).toEqual([{ type: 'prompt', payload: { text: 'hello' } }]);
        });

        test('does not repeat an answered prompt', () => {
            client.type('hello');
            client.output('answer');
            client.socket.drop();
            jest.advanceTimersByTime(600);
            client.socket.open();
            expect(client.sent('prompt')).toEqual([]);
        });

        test('sending while disconnected opens one connection, not two', () => {
            client.socket.drop();
            client.type('hello');
            jest.advanceTimersByTime(10000);
            expect(client.sockets).toHaveLength(2);
        });
    });

    describe('input', () => {
        test('sends the prompt, shows it as text and clears the field', () => {
            client.type('  <b>hi</b> ');
            expect(client.sent('prompt')).toEqual([
                { type: 'prompt', payload: { text: '<b>hi</b>' } }
            ]);
            expect(client.messages('user-message')[0].querySelector('.message-content').textContent)
                .toBe('<b>hi</b>');
            expect(client.$('#inputField').value).toBe('');
            expect(client.$('.welcome-message')).toBeNull();
        });

        test('sends nothing for blank input', () => {
            client.type('   ');
            expect(client.sent('prompt')).toEqual([]);
        });

        test('Enter sends, Shift+Enter does not', () => {
            const input = client.$('#inputField');
            const press = (shiftKey) => input.dispatchEvent(
                new KeyboardEvent('keydown', { key: 'Enter', shiftKey, cancelable: true })
            );
            input.value = 'one';
            press(true);
            expect(client.sent('prompt')).toHaveLength(0);
            press(false);
            expect(client.sent('prompt')).toHaveLength(1);
        });

        test('control strip sends keys', () => {
            const touch = (key, type) =>
                client.$(`[data-key="${key}"]`).dispatchEvent(new Event(type, { cancelable: true }));
            const keys = () => client.sent('key').map(m => m.payload.key);

            touch('TAB', 'touchstart');
            touch('ESC', 'touchstart');
            touch('ESC', 'touchend');
            expect(keys()).toEqual(['TAB', 'ESC']);

            touch('ESC', 'touchstart');
            jest.advanceTimersByTime(600);
            touch('ESC', 'touchend');
            expect(keys()).toEqual(['TAB', 'ESC', 'CTRL_C']);

            touch('UP', 'touchstart');
            jest.advanceTimersByTime(250);
            touch('UP', 'touchend');
            jest.advanceTimersByTime(1000);
            expect(keys().filter(k => k === 'UP')).toHaveLength(3);
        });
    });

    describe('output', () => {
        test('indicators show until the first output', () => {
            client.type('hello');
            expect(client.$('#thinking-indicator')).not.toBeNull();
            expect(client.$('.progress-bar')).not.toBeNull();
            client.output('answer');
            jest.advanceTimersByTime(300);
            expect(client.$('#thinking-indicator')).toBeNull();
            expect(client.$('.progress-bar')).toBeNull();
        });

        test('a prompt sent while the progress bar fades out gets its own bar', () => {
            client.type('one');
            client.socket.receive('chunk', { text: 'answer', done: false });
            client.type('two');
            jest.advanceTimersByTime(1000);
            expect(document.querySelectorAll('.progress-bar')).toHaveLength(1);
        });

        test('collects chunks in one message, tags shown as text', () => {
            client.output('one ', '<script>two</script>');
            const outputs = document.querySelectorAll('#messages .message');
            expect(outputs).toHaveLength(1);
            expect(outputs[0].textContent).toBe('one <script>two</script>');
            expect(outputs[0].querySelector('script')).toBeNull();
        });

        test('renders during continuous output', () => {
            for (let i = 0; i < 10; i++) {
                client.socket.receive('chunk', { text: 'x', done: false });
                jest.advanceTimersByTime(50);
            }
            expect(client.$('#messages .message').textContent).toMatch(/^x{8,10}$/);
        });

        test('done finishes the message and leaves no empty one behind', () => {
            client.socket.receive('chunk', { text: 'first', done: false });
            client.done();
            jest.advanceTimersByTime(1000);
            expect(document.querySelectorAll('#messages .message')).toHaveLength(1);
            expect(document.querySelectorAll('.message-timestamp')).toHaveLength(1);

            client.output('second');
            expect(document.querySelectorAll('#messages .message')).toHaveLength(2);
        });

        test('a server error ends the wait and is shown', () => {
            client.type('hello');
            client.socket.receive('error', { message: 'no claude' });
            expect(client.$('#thinking-indicator')).toBeNull();
            expect(client.messages('error-message')[0].textContent).toBe('no claude');
        });

        test('output after clearing the display starts a new message', () => {
            client.output('old');
            client.$('#clearBtn').click();
            client.output('new');
            expect(client.$('#messages').textContent.trim()).toBe('new');
        });

        test('status log lines are shown', () => {
            client.socket.receive('status_log', { text: 'starting' }, 1);
            expect(client.messages('status-log')[0].textContent).toBe('starting');
        });
    });

    describe('menu', () => {
        test('restart asks the server and closes the menu', () => {
            client.$('#menuBtn').click();
            expect(client.$('#menuSheet').classList.contains('open')).toBe(true);
            client.$('#restartBtn').click();
            expect(client.sent('restart')).toHaveLength(1);
            expect(client.$('#menuSheet').classList.contains('open')).toBe(false);
        });
    });

    describe('file browser', () => {
        beforeEach(() => {
            client.$('#filesBtn').click();
            client.socket.receive('file_tree', { tree: TREE });
        });

        test('opens and shows the tree', () => {
            expect(client.sent('get_files')).toEqual([
                { type: 'get_files', payload: { path: '', depth: 2 } }
            ]);
            expect(client.$('#fileBrowserModal').classList.contains('open')).toBe(true);
            expect(Array.from(document.querySelectorAll('.file-name')).map(e => e.textContent))
                .toEqual(['src', 'a "b".py', '<b>.txt']);

            fileItem('src').click();
            expect(fileItem('src').classList.contains('expanded')).toBe(true);

            client.$('#fileBackBtn').click();
            expect(client.$('#fileBrowserModal').classList.contains('open')).toBe(false);
        });

        test('previews a file and pastes its content', () => {
            fileItem('<b>.txt').click();
            expect(client.sent('get_file_content')[0].payload.path).toBe('<b>.txt');
            client.socket.receive('file_content', { name: '<b>.txt', content: 'body' });
            expect(client.$('#previewContent').textContent).toBe('body');

            client.$('#injectContentBtn').click();
            expect(client.$('#inputField').value).toBe('```\nbody\n```');
            expect(client.$('#fileBrowserModal').classList.contains('open')).toBe(false);
        });

        test('a file that cannot be read does not paste the previous one', () => {
            fileItem('<b>.txt').click();
            client.socket.receive('file_content', { name: '<b>.txt', content: 'body' });
            fileItem('src/a "b".py').click();
            client.socket.receive('file_content', { error: 'too large' });
            client.$('#injectContentBtn').click();
            expect(client.$('#inputField').value).toBe('');
        });

        test('references a selected file, and again from the recent files', () => {
            fileItem('<b>.txt').click();
            client.$('#referencePathBtn').click();
            expect(client.$('#inputField').value).toBe('@file:<b>.txt');

            client.$('#attachBtn').click();
            client.$('.recent-file-item').click();
            expect(client.$('#inputField').value).toBe('@file:<b>.txt @file:<b>.txt');
        });

        test('marks changed files whatever characters their path has', () => {
            const path = 'src/a "b".py';
            client.socket.receive('file_change', { path, change: 'modified' });
            expect(fileItem(path).classList.contains('modified')).toBe(true);
            expect(fileItem(path).querySelectorAll('.file-modified')).toHaveLength(1);
            client.socket.receive('file_change', { path, change: 'deleted' });
            expect(fileItem(path).classList.contains('modified')).toBe(false);
        });

        test('searches after typing pauses', () => {
            const input = client.$('#fileSearchInput');
            const search = (value) => {
                input.value = value;
                input.dispatchEvent(new Event('input'));
            };
            search('ma');
            search('main');
            jest.advanceTimersByTime(400);
            expect(client.sent('search_files').map(m => m.payload.query)).toEqual(['main']);

            client.socket.receive('search_results', {
                query: 'main', results: [{ name: 'main.py', path: 'src/main.py', is_dir: false }]
            });
            expect(client.$('.file-name').textContent).toBe('src/main.py');
            client.socket.receive('search_results', { query: 'main', results: [] });
            expect(client.$('#fileTree').textContent).toBe('No files found');
        });
    });
});
