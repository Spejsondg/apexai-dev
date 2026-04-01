/**
 * Diagnostics Watcher - Monitors LSP diagnostics in real-time.
 *
 * Watches for "red squiggly lines" (errors/warnings) in the editor
 * and sends them to the AI backend for proactive analysis.
 */

import * as vscode from 'vscode';
import { ApiClient } from './api-client';
import { WebSocketClient } from './websocket-client';

export class DiagnosticsWatcher {
    private apiClient: ApiClient;
    private wsClient: WebSocketClient;
    private debounceTimer: NodeJS.Timeout | null = null;
    private debounceDelay: number = 2000; // 2 seconds

    constructor(apiClient: ApiClient, wsClient: WebSocketClient) {
        this.apiClient = apiClient;
        this.wsClient = wsClient;
    }

    /**
     * Activate the diagnostics watcher.
     */
    activate(context: vscode.ExtensionContext): void {
        // Watch for diagnostic changes (errors, warnings in code)
        context.subscriptions.push(
            vscode.languages.onDidChangeDiagnostics((event) => {
                this.onDiagnosticsChanged(event);
            })
        );

        console.log('ApexAI DiagnosticsWatcher activated');
    }

    private onDiagnosticsChanged(event: vscode.DiagnosticChangeEvent): void {
        // Debounce to avoid flooding the server
        if (this.debounceTimer) {
            clearTimeout(this.debounceTimer);
        }

        this.debounceTimer = setTimeout(() => {
            this.sendDiagnostics(event.uris);
        }, this.debounceDelay);
    }

    private async sendDiagnostics(uris: readonly vscode.Uri[]): Promise<void> {
        for (const uri of uris) {
            // Only send C# file diagnostics
            if (!uri.fsPath.endsWith('.cs') && !uri.fsPath.endsWith('.cshtml')) {
                continue;
            }

            const diagnostics = vscode.languages.getDiagnostics(uri);
            if (diagnostics.length === 0) {
                continue;
            }

            // Filter to errors and warnings only
            const relevantDiagnostics = diagnostics
                .filter(
                    (d) =>
                        d.severity === vscode.DiagnosticSeverity.Error ||
                        d.severity === vscode.DiagnosticSeverity.Warning
                )
                .map((d) => ({
                    message: d.message,
                    severity: d.severity === vscode.DiagnosticSeverity.Error ? 'error' : 'warning',
                    range: {
                        startLine: d.range.start.line,
                        startChar: d.range.start.character,
                        endLine: d.range.end.line,
                        endChar: d.range.end.character,
                    },
                    code: d.code?.toString() ?? '',
                    source: d.source ?? '',
                }));

            if (relevantDiagnostics.length === 0) {
                continue;
            }

            // Send via WebSocket if connected, otherwise use REST
            if (this.wsClient.isConnected) {
                this.wsClient.send({
                    type: 'diagnostic',
                    file_path: uri.fsPath,
                    diagnostics: relevantDiagnostics,
                    language: 'csharp',
                });
            } else {
                try {
                    await this.apiClient.sendDiagnostics(
                        uri.fsPath,
                        relevantDiagnostics,
                        'csharp'
                    );
                } catch (error) {
                    // Silently fail - diagnostics are best-effort
                    console.warn('Failed to send diagnostics:', error);
                }
            }
        }
    }
}
