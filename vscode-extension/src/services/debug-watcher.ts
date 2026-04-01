/**
 * Debug Watcher - Monitors DAP (Debug Adapter Protocol) events.
 *
 * When debugging an application and an exception occurs, this watcher
 * captures the full context (stack trace, local variables, exception info)
 * and sends it to the AI backend for immediate analysis.
 *
 * The AI sees the error before the user even asks about it.
 */

import * as vscode from 'vscode';
import { ApiClient } from './api-client';
import { WebSocketClient } from './websocket-client';

export class DebugWatcher {
    private apiClient: ApiClient;
    private wsClient: WebSocketClient;

    constructor(apiClient: ApiClient, wsClient: WebSocketClient) {
        this.apiClient = apiClient;
        this.wsClient = wsClient;
    }

    /**
     * Activate the debug watcher.
     */
    activate(context: vscode.ExtensionContext): void {
        // Watch for debug session events
        context.subscriptions.push(
            vscode.debug.onDidStartDebugSession((session) => {
                console.log(`ApexAI: Debug session started: ${session.name}`);
            })
        );

        context.subscriptions.push(
            vscode.debug.onDidTerminateDebugSession((session) => {
                console.log(`ApexAI: Debug session ended: ${session.name}`);
            })
        );

        // Watch for stopped events (breakpoints, exceptions)
        context.subscriptions.push(
            vscode.debug.onDidChangeActiveStackItem(async () => {
                await this.onStackFrameChanged();
            })
        );

        // Watch for breakpoint changes
        context.subscriptions.push(
            vscode.debug.onDidChangeBreakpoints((event) => {
                this.onBreakpointsChanged(event);
            })
        );

        console.log('ApexAI DebugWatcher activated');
    }

    private async onStackFrameChanged(): Promise<void> {
        const session = vscode.debug.activeDebugSession;
        if (!session) {
            return;
        }

        try {
            // Get current thread info
            const threadsResponse = await session.customRequest('threads');
            const threads = threadsResponse.threads as Array<{ id: number; name: string }>;

            if (threads.length === 0) {
                return;
            }

            // Get stack trace for the first (active) thread
            const stackResponse = await session.customRequest('stackTrace', {
                threadId: threads[0].id,
                startFrame: 0,
                levels: 10,
            });

            const frames = stackResponse.stackFrames as Array<{
                id: number;
                name: string;
                source?: { path?: string };
                line?: number;
            }>;

            if (frames.length === 0) {
                return;
            }

            const topFrame = frames[0];

            // Get local variables from the top frame
            const scopesResponse = await session.customRequest('scopes', {
                frameId: topFrame.id,
            });

            const scopes = scopesResponse.scopes as Array<{
                name: string;
                variablesReference: number;
            }>;

            const localVariables: Record<string, unknown> = {};

            for (const scope of scopes) {
                if (scope.name === 'Locals' || scope.name === 'Arguments') {
                    try {
                        const varsResponse = await session.customRequest('variables', {
                            variablesReference: scope.variablesReference,
                        });

                        const vars = varsResponse.variables as Array<{
                            name: string;
                            value: string;
                            type?: string;
                        }>;

                        for (const v of vars) {
                            localVariables[v.name] = {
                                value: v.value,
                                type: v.type ?? 'unknown',
                            };
                        }
                    } catch {
                        // Some scopes may not be readable
                    }
                }
            }

            // Build stack trace string
            const stackTraceStr = frames
                .map((f) => `  at ${f.name} (${f.source?.path ?? 'unknown'}:${f.line ?? 0})`)
                .join('\n');

            // Send debug event to backend
            const debugEvent = {
                event_type: 'stopped',
                file_path: topFrame.source?.path ?? '',
                line: topFrame.line ?? 0,
                stack_trace: stackTraceStr,
                local_variables: localVariables,
                exception_message: '',
                exception_type: '',
            };

            if (this.wsClient.isConnected) {
                this.wsClient.send({
                    type: 'debug_event',
                    ...debugEvent,
                });
            } else {
                try {
                    await this.apiClient.sendDebugEvent(debugEvent);
                } catch (error) {
                    console.warn('Failed to send debug event:', error);
                }
            }
        } catch (error) {
            // Debug adapter may not support all requests
            console.warn('Failed to capture debug state:', error);
        }
    }

    private onBreakpointsChanged(_event: vscode.BreakpointsChangeEvent): void {
        // Track breakpoint changes for context
        // This could be used to understand what the user is investigating
    }
}
