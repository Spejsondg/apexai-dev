/**
 * Chat View Provider - WebView-based Command Center sidebar.
 *
 * Provides the main UI for interacting with ApexAI Dev.
 * Shows agent messages, task progress, and allows sending commands.
 */

import * as vscode from 'vscode';
import { ApiClient } from '../services/api-client';
import { WebSocketClient } from '../services/websocket-client';

export class ChatViewProvider implements vscode.WebviewViewProvider {
    private webviewView: vscode.WebviewView | undefined;
    private apiClient: ApiClient;
    private wsClient: WebSocketClient;
    private sessionId: string = '';

    constructor(
        private readonly extensionUri: vscode.Uri,
        apiClient: ApiClient,
        wsClient: WebSocketClient
    ) {
        this.apiClient = apiClient;
        this.wsClient = wsClient;

        // Listen for WebSocket messages
        this.wsClient.onMessage((data) => {
            this.onBackendMessage(data);
        });
    }

    resolveWebviewView(
        webviewView: vscode.WebviewView,
        _context: vscode.WebviewViewResolveContext,
        _token: vscode.CancellationToken
    ): void {
        this.webviewView = webviewView;

        webviewView.webview.options = {
            enableScripts: true,
            localResourceRoots: [this.extensionUri],
        };

        webviewView.webview.html = this.getHtmlContent();

        // Handle messages from the webview
        webviewView.webview.onDidReceiveMessage(async (message: { type: string; text?: string }) => {
            switch (message.type) {
                case 'sendMessage':
                    if (message.text) {
                        await this.sendMessage(message.text);
                    }
                    break;
                case 'requestStatus':
                    await this.sendStatus();
                    break;
            }
        });
    }

    /**
     * Send a message to the AI backend.
     */
    async sendMessage(text: string): Promise<void> {
        // Get current editor context
        const editor = vscode.window.activeTextEditor;
        const context: Record<string, unknown> = {};

        if (editor) {
            context['activeFile'] = editor.document.uri.fsPath;
            context['language'] = editor.document.languageId;
            context['cursorLine'] = editor.selection.active.line;
            context['selectedText'] = editor.document.getText(editor.selection);
        }

        // Show user message in webview
        this.postToWebview({
            type: 'userMessage',
            text,
        });

        // Show loading state
        this.postToWebview({
            type: 'agentMessage',
            agent: 'system',
            text: 'Przetwarzanie...',
            isLoading: true,
        });

        try {
            const result = await this.apiClient.sendChat(text, context, this.sessionId);
            this.sessionId = result.session_id;

            // Show agent messages
            for (const msg of result.messages) {
                this.postToWebview({
                    type: 'agentMessage',
                    agent: this.extractAgent(msg),
                    text: msg,
                    isLoading: false,
                });
            }

            // Show diffs if any
            if (result.diffs && result.diffs.length > 0) {
                this.postToWebview({
                    type: 'diffsReady',
                    count: result.diffs.length,
                    files: result.diffs.map((d) => d.file_path),
                });
            }

            // Show build result
            if (result.build_result) {
                this.postToWebview({
                    type: 'buildResult',
                    success: result.build_result.success,
                    errors: result.build_result.errors,
                    warnings: result.build_result.warnings,
                });
            }
        } catch (error) {
            this.postToWebview({
                type: 'error',
                text: `Błąd połączenia: ${error}`,
            });
        }
    }

    private async sendStatus(): Promise<void> {
        try {
            const status = await this.apiClient.getStatus();
            this.postToWebview({
                type: 'status',
                data: status,
            });
        } catch {
            this.postToWebview({
                type: 'status',
                data: { error: 'Nie można połączyć z serwerem' },
            });
        }
    }

    private onBackendMessage(data: Record<string, unknown>): void {
        // Forward WebSocket messages to the webview
        this.postToWebview({
            type: 'wsMessage',
            data,
        });
    }

    private postToWebview(message: Record<string, unknown>): void {
        if (this.webviewView) {
            this.webviewView.webview.postMessage(message);
        }
    }

    private extractAgent(message: string): string {
        const match = message.match(/^\[(\w+)\]/);
        return match ? match[1].toLowerCase() : 'system';
    }

    private getHtmlContent(): string {
        return `<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ApexAI Dev - Centrum Dowodzenia</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: var(--vscode-font-family);
            font-size: var(--vscode-font-size);
            color: var(--vscode-foreground);
            background: var(--vscode-sideBar-background);
            display: flex;
            flex-direction: column;
            height: 100vh;
        }
        .header {
            padding: 12px;
            border-bottom: 1px solid var(--vscode-panel-border);
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .header h2 {
            font-size: 14px;
            font-weight: 600;
        }
        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #4caf50;
        }
        .status-dot.offline { background: #f44336; }
        .messages {
            flex: 1;
            overflow-y: auto;
            padding: 12px;
        }
        .message {
            margin-bottom: 12px;
            padding: 8px 12px;
            border-radius: 8px;
            font-size: 13px;
            line-height: 1.4;
            word-break: break-word;
        }
        .message.user {
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            margin-left: 20%;
            text-align: right;
        }
        .message.agent {
            background: var(--vscode-editor-background);
            border: 1px solid var(--vscode-panel-border);
            margin-right: 10%;
        }
        .message.error {
            background: var(--vscode-inputValidation-errorBackground);
            border: 1px solid var(--vscode-inputValidation-errorBorder);
        }
        .message .agent-name {
            font-weight: 600;
            font-size: 11px;
            text-transform: uppercase;
            color: var(--vscode-textLink-foreground);
            margin-bottom: 4px;
        }
        .message.loading::after {
            content: '...';
            animation: dots 1.5s infinite;
        }
        @keyframes dots {
            0%, 20% { content: '.'; }
            40% { content: '..'; }
            60%, 100% { content: '...'; }
        }
        .input-area {
            padding: 12px;
            border-top: 1px solid var(--vscode-panel-border);
            display: flex;
            gap: 8px;
        }
        .input-area input {
            flex: 1;
            padding: 8px 12px;
            border: 1px solid var(--vscode-input-border);
            background: var(--vscode-input-background);
            color: var(--vscode-input-foreground);
            border-radius: 4px;
            font-size: 13px;
            outline: none;
        }
        .input-area input:focus {
            border-color: var(--vscode-focusBorder);
        }
        .input-area button {
            padding: 8px 16px;
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-size: 13px;
        }
        .input-area button:hover {
            background: var(--vscode-button-hoverBackground);
        }
        .diff-banner {
            padding: 8px 12px;
            background: var(--vscode-editorInfo-background);
            border: 1px solid var(--vscode-editorInfo-border);
            border-radius: 4px;
            margin: 8px 12px;
            cursor: pointer;
        }
        .build-result {
            padding: 8px 12px;
            border-radius: 4px;
            margin: 4px 0;
            font-family: var(--vscode-editor-font-family);
            font-size: 12px;
        }
        .build-result.success { color: #4caf50; }
        .build-result.failure { color: #f44336; }
    </style>
</head>
<body>
    <div class="header">
        <div class="status-dot" id="statusDot"></div>
        <h2>ApexAI Dev</h2>
        <span style="flex:1"></span>
        <span style="font-size:11px;opacity:0.7">Centrum Dowodzenia</span>
    </div>

    <div class="messages" id="messages">
        <div class="message agent">
            <div class="agent-name">System</div>
            Witaj! Jestem ApexAI Dev - Twoj cyfrowy wspolnik.
            Napisz polecenie lub pytanie dotyczace projektu ApexOS.
        </div>
    </div>

    <div class="input-area">
        <input type="text" id="messageInput"
               placeholder="Napisz polecenie..."
               autofocus />
        <button id="sendBtn">Wyslij</button>
    </div>

    <script>
        const vscode = acquireVsCodeApi();
        const messagesDiv = document.getElementById('messages');
        const input = document.getElementById('messageInput');
        const sendBtn = document.getElementById('sendBtn');

        function addMessage(text, type, agentName) {
            const div = document.createElement('div');
            div.className = 'message ' + type;
            if (agentName && type !== 'user') {
                const nameDiv = document.createElement('div');
                nameDiv.className = 'agent-name';
                nameDiv.textContent = agentName;
                div.appendChild(nameDiv);
            }
            const textNode = document.createTextNode(text);
            div.appendChild(textNode);
            messagesDiv.appendChild(div);
            messagesDiv.scrollTop = messagesDiv.scrollHeight;
        }

        function sendMessage() {
            const text = input.value.trim();
            if (!text) return;
            vscode.postMessage({ type: 'sendMessage', text: text });
            input.value = '';
        }

        sendBtn.addEventListener('click', sendMessage);
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });

        window.addEventListener('message', (event) => {
            const msg = event.data;
            switch (msg.type) {
                case 'userMessage':
                    addMessage(msg.text, 'user');
                    break;
                case 'agentMessage':
                    if (!msg.isLoading) {
                        addMessage(msg.text, 'agent', msg.agent);
                    }
                    break;
                case 'error':
                    addMessage(msg.text, 'error');
                    break;
                case 'diffsReady':
                    addMessage(
                        'Gotowe! ' + msg.count + ' plik(ow) zmodyfikowanych: ' +
                        msg.files.join(', '),
                        'agent', 'system'
                    );
                    break;
                case 'buildResult':
                    const resultText = msg.success
                        ? 'Build SUKCES'
                        : 'Build BLAD: ' + (msg.errors || []).join('; ');
                    addMessage(resultText, msg.success ? 'agent' : 'error', 'qa');
                    break;
            }
        });

        // Request initial status
        vscode.postMessage({ type: 'requestStatus' });
    </script>
</body>
</html>`;
    }
}
