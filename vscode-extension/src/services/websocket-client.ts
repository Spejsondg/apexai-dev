/**
 * WebSocket client for real-time communication with the ApexAI backend.
 *
 * Provides bidirectional, instant communication for:
 * - Streaming agent status updates
 * - Real-time diff previews
 * - Build output streaming
 * - Diagnostic notifications
 */

import * as vscode from 'vscode';
import WebSocket from 'ws';

type MessageHandler = (data: Record<string, unknown>) => void;

export class WebSocketClient {
    private ws: WebSocket | null = null;
    private url: string;
    private reconnectInterval: number = 5000;
    private reconnectTimer: NodeJS.Timeout | null = null;
    private messageHandlers: MessageHandler[] = [];
    private isConnecting: boolean = false;

    constructor(url: string) {
        this.url = url;
    }

    /**
     * Connect to the WebSocket server.
     */
    connect(): void {
        if (this.isConnecting || (this.ws && this.ws.readyState === WebSocket.OPEN)) {
            return;
        }

        this.isConnecting = true;

        try {
            this.ws = new WebSocket(this.url);

            this.ws.on('open', () => {
                this.isConnecting = false;
                console.log('ApexAI WebSocket connected');
                vscode.window.setStatusBarMessage('ApexAI: Connected', 3000);

                // Clear reconnect timer
                if (this.reconnectTimer) {
                    clearTimeout(this.reconnectTimer);
                    this.reconnectTimer = null;
                }
            });

            this.ws.on('message', (data: WebSocket.Data) => {
                try {
                    const parsed = JSON.parse(data.toString()) as Record<string, unknown>;
                    this.notifyHandlers(parsed);
                } catch (error) {
                    console.error('Failed to parse WebSocket message:', error);
                }
            });

            this.ws.on('close', () => {
                this.isConnecting = false;
                console.log('ApexAI WebSocket disconnected');
                this.scheduleReconnect();
            });

            this.ws.on('error', (error: Error) => {
                this.isConnecting = false;
                console.error('ApexAI WebSocket error:', error.message);
                // Don't show error on every reconnect attempt
            });
        } catch (error) {
            this.isConnecting = false;
            this.scheduleReconnect();
        }
    }

    /**
     * Disconnect from the WebSocket server.
     */
    disconnect(): void {
        if (this.reconnectTimer) {
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }

        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }

    /**
     * Send a message through the WebSocket.
     */
    send(data: Record<string, unknown>): void {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify(data));
        } else {
            console.warn('WebSocket not connected, message dropped');
        }
    }

    /**
     * Send a chat message.
     */
    sendChat(content: string, context: Record<string, unknown> = {}, sessionId: string = ''): void {
        this.send({
            type: 'chat',
            content,
            context,
            session_id: sessionId,
        });
    }

    /**
     * Register a message handler.
     */
    onMessage(handler: MessageHandler): void {
        this.messageHandlers.push(handler);
    }

    /**
     * Check if WebSocket is connected.
     */
    get isConnected(): boolean {
        return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
    }

    private notifyHandlers(data: Record<string, unknown>): void {
        for (const handler of this.messageHandlers) {
            try {
                handler(data);
            } catch (error) {
                console.error('Message handler error:', error);
            }
        }
    }

    private scheduleReconnect(): void {
        if (this.reconnectTimer) {
            return;
        }

        this.reconnectTimer = setTimeout(() => {
            this.reconnectTimer = null;
            this.connect();
        }, this.reconnectInterval);
    }
}
