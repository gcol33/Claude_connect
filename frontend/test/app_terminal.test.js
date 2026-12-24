/**
 * Tests of the terminal-mode client (app_terminal.js)
 */

const { startClient } = require('./harness');

describe('terminal mode', () => {
    let client;
    beforeEach(() => { client = startClient('app_terminal.js'); });
    afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks(); });

    const terminal = () => client.$('.terminal-output .raw-output');
    /** Styled runs of the terminal output as [text, style]. */
    const spans = () => Array.from(terminal().querySelectorAll('span'))
        .map(span => [span.textContent, span.getAttribute('style')]);

    test('labels name the terminal', () => {
        expect(client.$('#restartBtn').textContent.trim()).toBe('Restart Terminal');
        expect(client.$('.welcome-message p').textContent).toBe('Connected to the terminal');
    });

    test('shows the state of the terminal session', () => {
        client.socket.receive('status', { terminal: 'stopped' });
        expect(client.$('#statusDot').className).toBe('status-dot dead');
        client.socket.receive('status', { terminal: 'running' });
        expect(client.$('#statusDot').className).toBe('status-dot connected');
    });

    describe('ANSI styles', () => {
        test('colors and bold, alone and combined', () => {
            client.output('\x1b[31mred\x1b[0m \x1b[1mbold\x1b[m \x1b[1;92mboth\x1b[0m plain');
            expect(terminal().textContent).toBe('red bold both plain');
            expect(spans()).toEqual([
                ['red', 'color: #e06c75'],
                ['bold', 'font-weight: bold'],
                ['both', 'font-weight: bold; color: #98c379'],
            ]);
        });

        test('two-digit codes, as ls writes them', () => {
            client.output('\x1b[0m\x1b[01;34mdir\x1b[0m');
            expect(spans()).toEqual([['dir', 'font-weight: bold; color: #61afef']]);
        });

        test('codes that end one attribute', () => {
            client.output('\x1b[1;31ma\x1b[22mb\x1b[39mc');
            expect(terminal().textContent).toBe('abc');
            expect(spans()).toEqual([
                ['a', 'font-weight: bold; color: #e06c75'],
                ['b', 'color: #e06c75'],
            ]);
        });

        test('extended colors', () => {
            client.output(
                '\x1b[38;5;196ma\x1b[38;5;244mb\x1b[38;2;1;2;3mc\x1b[0m\x1b[48;5;1md\x1b[38;5;9me'
            );
            expect(terminal().textContent).toBe('abcde');
            expect(spans()).toEqual([
                ['a', 'color: rgb(255, 0, 0)'],
                ['b', 'color: rgb(128, 128, 128)'],
                ['c', 'color: rgb(1, 2, 3)'],
                ['e', 'color: #e06c75'],
            ]);
        });
    });

    test('drops prompt and cursor sequences', () => {
        client.output('\x1b[?2004h\x1b]0;user@host: ~\x07$ ls\r\n\x1b[?2004l\rfile\x1b[K\r\n');
        expect(terminal().textContent).toBe('$ ls\nfile\n');
    });

    test('a sequence cut between two chunks', () => {
        client.output('a\x1b[3');
        expect(terminal().textContent).toBe('a');
        client.output('1mb');
        expect(terminal().textContent).toBe('ab');
        expect(spans()).toEqual([['b', 'color: #e06c75']]);
    });

    test('a line rewritten after a carriage return shows its last state', () => {
        client.output('\x1b[32m 10%\r 50%\r100%\r\ndone');
        expect(terminal().textContent).toBe('100%\ndone');
    });

    describe('Claude detection', () => {
        const chunks = ['# Header\r\n', '\r\n- \x1b[1mitem\x1b[0m\r\n', '\r\n1. first\r\n'];

        test('renders Markdown from the third markdown-like chunk', () => {
            client.output(...chunks.slice(0, 2));
            expect(client.messages('claude-message')).toHaveLength(0);
            client.output(chunks[2]);
            const message = client.messages('claude-message')[0];
            expect(message.querySelector('h1').textContent).toBe('Header');
            expect(message.querySelector('ul li').textContent.trim()).toBe('item');
        });

        test('keeps plain output as terminal text', () => {
            client.output('plain', ' more', ' still', ' text');
            expect(client.messages('claude-message')).toHaveLength(0);
            expect(terminal().textContent).toBe('plain more still text');
        });

        test('starts again with the next command', () => {
            client.output(...chunks);
            client.type('ls');
            client.output('# one');
            expect(client.messages('claude-message')).toHaveLength(1);
            expect(terminal().textContent).toBe('# one');
        });
    });
});
