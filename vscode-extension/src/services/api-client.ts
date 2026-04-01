/**
 * REST API client for the ApexAI backend.
 *
 * Handles all HTTP communication with the FastAPI server.
 */

import * as http from 'http';
import * as https from 'https';

interface ChatResponse {
    session_id: string;
    task_id: string;
    status: string;
    messages: string[];
    diffs: DiffData[];
    build_result: BuildResultData | null;
}

interface DiffData {
    diff_id: string;
    file_path: string;
    original_content: string;
    modified_content: string;
    diff_text: string;
    agent: string;
}

interface BuildResultData {
    success: boolean;
    output: string;
    errors: string[];
    warnings: string[];
    attempt: number;
}

interface ProjectInfoData {
    name: string;
    root_path: string;
    total_files: number;
    total_classes: number;
    total_methods: number;
    frameworks: string[];
    indexed: boolean;
}

interface StatusData {
    services: {
        neo4j: boolean;
        chromadb: boolean;
        redis: boolean;
        docker: boolean;
    };
    graph_stats: Record<string, number>;
    vector_stats: Record<string, number>;
    connected_clients: number;
}

export class ApiClient {
    private baseUrl: string;

    constructor(baseUrl: string) {
        this.baseUrl = baseUrl;
    }

    /**
     * Send a chat message to the AI backend.
     */
    async sendChat(
        content: string,
        context: Record<string, unknown> = {},
        sessionId: string = ''
    ): Promise<ChatResponse> {
        return this.post<ChatResponse>('/api/chat', {
            content,
            context,
            session_id: sessionId,
        });
    }

    /**
     * Respond to a proposed diff.
     */
    async respondToDiff(
        diffId: string,
        action: 'accept' | 'reject' | 'comment',
        comment: string = ''
    ): Promise<{ status: string }> {
        return this.post<{ status: string }>('/api/diff/response', {
            diff_id: diffId,
            action,
            comment,
        });
    }

    /**
     * Send LSP diagnostics to the backend.
     */
    async sendDiagnostics(
        filePath: string,
        diagnostics: Record<string, unknown>[],
        language: string = 'csharp'
    ): Promise<{ status: string }> {
        return this.post<{ status: string }>('/api/diagnostics', {
            file_path: filePath,
            diagnostics,
            language,
        });
    }

    /**
     * Send a debug event to the backend.
     */
    async sendDebugEvent(event: Record<string, unknown>): Promise<{ status: string }> {
        return this.post<{ status: string }>('/api/debug/event', event);
    }

    /**
     * Index a project for analysis.
     */
    async indexProject(projectRoot: string): Promise<ProjectInfoData> {
        return this.post<ProjectInfoData>(
            `/api/project/index?project_root=${encodeURIComponent(projectRoot)}`,
            {}
        );
    }

    /**
     * Get system status.
     */
    async getStatus(): Promise<StatusData> {
        return this.get<StatusData>('/status');
    }

    /**
     * Health check.
     */
    async healthCheck(): Promise<{ status: string }> {
        return this.get<{ status: string }>('/health');
    }

    private async get<T>(path: string): Promise<T> {
        return new Promise((resolve, reject) => {
            const url = new URL(path, this.baseUrl);
            const client = url.protocol === 'https:' ? https : http;

            const req = client.get(url.toString(), (res) => {
                let data = '';
                res.on('data', (chunk: Buffer) => {
                    data += chunk.toString();
                });
                res.on('end', () => {
                    try {
                        resolve(JSON.parse(data) as T);
                    } catch {
                        reject(new Error(`Invalid JSON response: ${data}`));
                    }
                });
            });

            req.on('error', reject);
            req.setTimeout(30000, () => {
                req.destroy();
                reject(new Error('Request timeout'));
            });
        });
    }

    private async post<T>(path: string, body: Record<string, unknown>): Promise<T> {
        return new Promise((resolve, reject) => {
            const url = new URL(path, this.baseUrl);
            const client = url.protocol === 'https:' ? https : http;
            const postData = JSON.stringify(body);

            const options = {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Content-Length': Buffer.byteLength(postData),
                },
            };

            const req = client.request(url.toString(), options, (res) => {
                let data = '';
                res.on('data', (chunk: Buffer) => {
                    data += chunk.toString();
                });
                res.on('end', () => {
                    try {
                        resolve(JSON.parse(data) as T);
                    } catch {
                        reject(new Error(`Invalid JSON response: ${data}`));
                    }
                });
            });

            req.on('error', reject);
            req.setTimeout(120000, () => {
                req.destroy();
                reject(new Error('Request timeout'));
            });

            req.write(postData);
            req.end();
        });
    }
}
