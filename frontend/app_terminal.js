/**
 * Terminal Connect - client of the terminal mode
 * Shows PTY output with its ANSI colors, and Claude output as Markdown.
 */

(function() {
    'use strict';

    const { start, escapeHtml, isMarkdownLike } = window.ConnectClient;

    // Number of markdown-like chunks to trigger Claude rendering
    const CLAUDE_DETECTION_THRESHOLD = 3;

    // Colors 0-7 and their bright variants 8-15
    const PALETTE = [
        '#000', '#e06c75', '#98c379', '#e5c07b', '#61afef', '#c678dd', '#56b6c2', '#abb2bf',
        '#5c6370', '#e06c75', '#98c379', '#e5c07b', '#61afef', '#c678dd', '#56b6c2', '#fff',
    ];

    // Escape sequences (ECMA-48): CSI, OSC (window title), then two-character ones
    const ESCAPE = /\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[ -/]*[0-~])/g;
    const PARTIAL_ESCAPE = /\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b]*\x1b?|[ -/]*)$/;
    // Style changes (SGR); the other sequences have no meaning in a transcript
    const STYLE = /\x1b\[([0-9;]*)m/;
    const CONTROL = /[\x00-\x08\x0b-\x1a\x1c-\x1f\x7f]/g;

    /** Reduce PTY output to text and style sequences. */
    function toTranscript(output) {
        return output
            .replace(PARTIAL_ESCAPE, '')
            .replace(ESCAPE, (sequence) => STYLE.test(sequence) ? sequence : '')
            .split('\n')
            .map((line) => {
                // A carriage return inside a line starts it again (progress bars)
                const parts = line.replace(/\r+$/, '').split('\r');
                const visible = parts.pop();
                const styles = parts.join('').match(new RegExp(STYLE, 'g')) || [];
                return styles.join('') + visible;
            })
            .join('\n')
            .replace(CONTROL, '');
    }

    /** Color n of the 256-color table. */
    function indexedColor(n) {
        if (n < 16) return PALETTE[n];
        if (n >= 232) {
            const gray = 8 + (n - 232) * 10;
            return `rgb(${gray}, ${gray}, ${gray})`;
        }
        const level = (step) => step === 0 ? 0 : 55 + step * 40;
        const index = n - 16;
        return `rgb(${level(Math.floor(index / 36))}, ${level(Math.floor(index / 6) % 6)}, ${level(index % 6)})`;
    }

    /** Apply the parameters of one SGR sequence to a style. */
    function applyStyle(style, params) {
        const codes = params.split(';').map(Number);

        while (codes.length > 0) {
            const code = codes.shift();

            if (code === 0) {
                style = { bold: false, color: null };
            } else if (code === 1) {
                style = { ...style, bold: true };
            } else if (code === 22) {
                style = { ...style, bold: false };
            } else if (code >= 30 && code <= 37) {
                style = { ...style, color: PALETTE[code - 30] };
            } else if (code >= 90 && code <= 97) {
                style = { ...style, color: PALETTE[code - 90 + 8] };
            } else if (code === 39) {
                style = { ...style, color: null };
            } else if (code === 38 || code === 48) {
                // Extended color: 5;n or 2;r;g;b. Backgrounds are not shown,
                // but their arguments must not be read as codes.
                const color = codes.shift() === 5
                    ? indexedColor(codes.shift())
                    : `rgb(${codes.splice(0, 3).join(', ')})`;
                if (code === 38) {
                    style = { ...style, color };
                }
            }
        }

        return style;
    }

    function ansiToHtml(output) {
        let style = { bold: false, color: null };

        // Splitting on a pattern with one group alternates text and parameters
        return toTranscript(output).split(STYLE).map((part, i) => {
            if (i % 2 === 1) {
                style = applyStyle(style, part);
                return '';
            }

            const css = [
                style.bold ? 'font-weight: bold' : '',
                style.color ? `color: ${style.color}` : ''
            ].filter(Boolean).join('; ');
            const html = escapeHtml(part);
            return css && part ? `<span style="${css}">${html}</span>` : html;
        }).join('');
    }

    function plainText(output) {
        return toTranscript(output).split(STYLE).filter((_, i) => i % 2 === 0).join('');
    }

    start({
        name: 'Terminal Connect',
        thinkingLabel: 'Processing',
        clearedHint: 'Terminal session is still active',
        copyTitle: 'Copy output',
        sync: false,
        sessionStatus: (payload) => payload.terminal,
        labels: {
            welcome: 'Connected to the terminal',
            placeholder: 'Type a command...',
            restart: 'Restart Terminal'
        },
        createFormat() {
            let markdownChunks = 0;

            return {
                add(chunk) {
                    if (isMarkdownLike(plainText(chunk))) {
                        markdownChunks++;
                    }
                },
                markdown(text) {
                    if (markdownChunks < CLAUDE_DETECTION_THRESHOLD) return null;
                    const plain = plainText(text);
                    return isMarkdownLike(plain) ? plain : null;
                },
                plainClass: 'terminal-output',
                plainHtml: ansiToHtml
            };
        }
    });
})();
