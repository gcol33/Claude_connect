/**
 * Tests of the print-mode client (app.js)
 */

const { startClient } = require('./harness');

describe('print mode', () => {
    let client;
    beforeEach(() => { client = startClient('app.js'); });
    afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks(); });

    test('asks for missed messages after connecting', () => {
        client.output('one', 'two');
        client.socket.drop();
        jest.advanceTimersByTime(600);
        client.socket.open();
        expect(client.sent('sync')).toEqual([{ type: 'sync', payload: { since: 2 } }]);
    });

    test('shows the state of the Claude session', () => {
        client.socket.receive('status', { claude: 'dead' });
        expect(client.$('#statusDot').className).toBe('status-dot dead');
        client.socket.receive('status', { claude: 'running' });
        expect(client.$('#statusDot').className).toBe('status-dot connected');
    });

    test('renders Markdown from the first chunk', () => {
        client.output('# Title\n\n**bold**\n\n```python\nprint(1)\n```\n');
        const message = client.messages('claude-message')[0];
        expect(message.querySelector('h1').textContent).toBe('Title');
        expect(message.querySelector('strong').textContent).toBe('bold');
        expect(message.querySelector('pre code').classList.contains('hljs')).toBe(true);
    });

    test('shows text without Markdown as it is', () => {
        client.output('plain  text\nline two');
        expect(client.$('.claude-message .raw-output').textContent).toBe('plain  text\nline two');
    });

    test('shows HTML in Markdown as text and disables script links', () => {
        client.output('# T\n\n<img src=x onerror=alert(1)>\n\na <i>b</i> [c](javascript:alert(1)) [d](https://x.org)');
        const message = client.messages('claude-message')[0];
        expect(message.querySelector('img, i')).toBeNull();
        expect(message.textContent).toContain('<img src=x onerror=alert(1)>');
        expect(Array.from(message.querySelectorAll('a')).map(a => a.getAttribute('href')))
            .toEqual(['#', 'https://x.org']);
    });

    test('copies the reply and its code blocks', () => {
        const reply = '# Title\n\n```\ncode\n```\n';
        client.output(reply);
        client.done();
        client.$('.message-copy-btn').click();
        client.$('.copy-btn').click();
        expect(navigator.clipboard.writeText.mock.calls).toEqual([[reply], ['code\n']]);
    });
});
