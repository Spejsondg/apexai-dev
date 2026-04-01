/**
 * ApexAI Dev - VS Code Extension Entry Point
 *
 * Activates the extension and registers all commands, providers, and listeners.
 * This is the "Senses" (Zmysly) layer of the architecture.
 */

import * as vscode from 'vscode';
import { WebSocketClient } from './services/websocket-client';
import { ApiClient } from './services/api-client';
import { ChatViewProvider } from './providers/chat-view-provider';
import { DiffProvider, DiffData } from './providers/diff-provider';
import { DiagnosticsWatcher } from './services/diagnostics-watcher';
import { DebugWatcher } from './services/debug-watcher';

let wsClient: WebSocketClient;
let apiClient: ApiClient;

export function activate(context: vscode.ExtensionContext): void {
    console.log('ApexAI Dev is activating...');

    const config = vscode.workspace.getConfiguration('apexai');
    const serverUrl = config.get<string>('serverUrl', 'http://localhost:8000');
    const wsUrl = config.get<string>('wsUrl', 'ws://localhost:8000/ws');

    // Initialize clients
    apiClient = new ApiClient(serverUrl);
    wsClient = new WebSocketClient(wsUrl);

    // Initialize providers
    const chatProvider = new ChatViewProvider(context.extensionUri, apiClient, wsClient);
    const diffProvider = new DiffProvider();

    // Register webview provider for sidebar chat
    context.subscriptions.push(
        vscode.window.registerWebviewViewProvider('apexai.chatView', chatProvider)
    );

    // Register commands
    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.openChat', () => {
            vscode.commands.executeCommand('apexai.chatView.focus');
        })
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.sendMessage', async () => {
            const message = await vscode.window.showInputBox({
                prompt: 'Enter your command for ApexAI',
                placeHolder: 'e.g., Add bulk delete to ClientsController...',
            });
            if (message) {
                await chatProvider.sendMessage(message);
            }
        })
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.indexProject', async () => {
            const folders = vscode.workspace.workspaceFolders;
            if (!folders) {
                vscode.window.showErrorMessage('No workspace folder open');
                return;
            }

            vscode.window.withProgress(
                {
                    location: vscode.ProgressLocation.Notification,
                    title: 'ApexAI: Indexing project...',
                    cancellable: false,
                },
                async () => {
                    try {
                        const result = await apiClient.indexProject(folders[0].uri.fsPath);
                        vscode.window.showInformationMessage(
                            `ApexAI: Indexed ${result.total_files} files, ` +
                            `${result.total_classes} classes, ` +
                            `${result.total_methods} methods`
                        );
                    } catch (error) {
                        vscode.window.showErrorMessage(
                            `ApexAI: Indexing failed: ${error}`
                        );
                    }
                }
            );
        })
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.showStatus', async () => {
            try {
                const status = await apiClient.getStatus();
                const statusMsg = [
                    `Neo4j: ${status.services.neo4j ? 'Connected' : 'Offline'}`,
                    `ChromaDB: ${status.services.chromadb ? 'Connected' : 'Offline'}`,
                    `Redis: ${status.services.redis ? 'Connected' : 'Offline'}`,
                    `Docker: ${status.services.docker ? 'Available' : 'Offline'}`,
                    `Clients: ${status.connected_clients}`,
                ].join(' | ');
                vscode.window.showInformationMessage(`ApexAI Status: ${statusMsg}`);
            } catch (error) {
                vscode.window.showErrorMessage(`ApexAI: Cannot connect to server: ${error}`);
            }
        })
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.acceptDiff', (diffId: string) => {
            diffProvider.respondToDiff(diffId, 'accept', apiClient);
        })
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('apexai.rejectDiff', (diffId: string) => {
            diffProvider.respondToDiff(diffId, 'reject', apiClient);
        })
    );

    // Initialize watchers
    const autoSendDiagnostics = config.get<boolean>('autoSendDiagnostics', true);
    const autoSendDebugEvents = config.get<boolean>('autoSendDebugEvents', true);

    if (autoSendDiagnostics) {
        const diagWatcher = new DiagnosticsWatcher(apiClient, wsClient);
        diagWatcher.activate(context);
    }

    if (autoSendDebugEvents) {
        const debugWatcher = new DebugWatcher(apiClient, wsClient);
        debugWatcher.activate(context);
    }

    // Connect WebSocket
    wsClient.connect();

    // Handle WebSocket messages for diff display
    wsClient.onMessage((data: Record<string, unknown>) => {
        if (data.type === 'result' && Array.isArray(data.diffs)) {
            for (const diff of data.diffs as DiffData[]) {
                diffProvider.showDiff(diff);
            }
        }
    });

    // Status bar item
    const statusBarItem = vscode.window.createStatusBarItem(
        vscode.StatusBarAlignment.Right,
        100
    );
    statusBarItem.text = '$(hubot) ApexAI';
    statusBarItem.tooltip = 'ApexAI Dev - Click to open Command Center';
    statusBarItem.command = 'apexai.openChat';
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);

    console.log('ApexAI Dev activated successfully');
}

export function deactivate(): void {
    if (wsClient) {
        wsClient.disconnect();
    }
    console.log('ApexAI Dev deactivated');
}
