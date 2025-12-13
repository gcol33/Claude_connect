// Markdown configuration additions (insert after Configuration section)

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

function finishMarkdownMessage() {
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
