/**
 * Loads index.html and the real client scripts into jsdom, with a stand-in for
 * the server side of the WebSocket. Timers are Jest fake timers.
 */

const fs = require('fs');
const path = require('path');

const FRONTEND = path.join(__dirname, '..');
const PAGE = new DOMParser().parseFromString(
    fs.readFileSync(path.join(FRONTEND, 'index.html'), 'utf-8'), 'text/html'
);
PAGE.querySelectorAll('script').forEach(script => script.remove());

class FakeSocket {
    static CONNECTING = 0;
    static OPEN = 1;
    static CLOSING = 2;
    static CLOSED = 3;

    constructor(url) {
        this.url = url;
        this.readyState = FakeSocket.CONNECTING;
        this.sent = [];
        FakeSocket.all.push(this);
    }

    send(data) {
        this.sent.push(JSON.parse(data));
    }

    // What the server or the network does
    open() {
        this.readyState = FakeSocket.OPEN;
        this.onopen();
    }

    drop(code = 1006) {
        this.readyState = FakeSocket.CLOSED;
        this.onclose({ code, reason: '' });
    }

    receive(type, payload, id) {
        this.onmessage({ data: JSON.stringify({ type, payload, id }) });
    }
}

/** Start the client with one mode script; returns handles to drive it. */
function startClient(script) {
    jest.useFakeTimers();
    jest.resetModules();
    jest.spyOn(console, 'log').mockImplementation(() => {});
    jest.spyOn(console, 'warn').mockImplementation(() => {});

    document.body.innerHTML = PAGE.body.innerHTML;
    FakeSocket.all = [];
    window.WebSocket = FakeSocket;
    window.marked = require('marked');
    window.hljs = require('highlight.js');
    navigator.clipboard = { writeText: jest.fn() };

    require('../core.js');
    require(path.join(FRONTEND, script));

    const $ = (selector) => document.querySelector(selector);
    const client = {
        $,
        sockets: FakeSocket.all,
        get socket() {
            return FakeSocket.all[FakeSocket.all.length - 1];
        },
        /** Messages of one type sent on the current socket. */
        sent: (type) => client.socket.sent.filter(m => m.type === type),
        type(text) {
            $('#inputField').value = text;
            $('#sendBtn').click();
        },
        /** Receive output chunks and let the client render them. */
        output(...chunks) {
            chunks.forEach((text, i) => client.socket.receive('chunk', { text, done: false }, i + 1));
            jest.advanceTimersByTime(200);
        },
        done() {
            client.socket.receive('chunk', { text: '', done: true });
        },
        messages: (className) => Array.from(document.querySelectorAll(`#messages .${className}`)),
    };
    client.socket.open();
    return client;
}

module.exports = { startClient };
