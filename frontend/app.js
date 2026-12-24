/**
 * Claude Connect - client of the print mode
 */

(function() {
    'use strict';

    const { start, escapeHtml, isMarkdownLike } = window.ConnectClient;

    start({
        name: 'Claude Connect',
        thinkingLabel: 'Claude is thinking',
        clearedHint: 'Claude session is still active',
        copyTitle: 'Copy response',
        sync: true,
        sessionStatus: (payload) => payload.claude,
        createFormat: () => ({
            add() {},
            markdown: (text) => isMarkdownLike(text) ? text : null,
            plainClass: 'claude-message',
            plainHtml: escapeHtml
        })
    });
})();
