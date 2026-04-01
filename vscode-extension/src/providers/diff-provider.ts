/**
 * Diff Provider - Shows side-by-side diff view for AI-generated changes.
 *
 * Displays a split-screen view with:
 * - Left: Original code
 * - Right: AI-modified code
 * - Green/Red highlights for changes
 * - Accept/Reject/Comment buttons
 */

import * as vscode from 'vscode';
import * as path from 'path';
import { ApiClient } from '../services/api-client';

export interface DiffData {
    diff_id: string;
    file_path: string;
    original_content: string;
    modified_content: string;
    diff_text: string;
    agent: string;
}

export class DiffProvider {
    private pendingDiffs: Map<string, DiffData> = new Map();

    /**
     * Show a diff view for AI-generated changes.
     */
    async showDiff(diff: DiffData): Promise<void> {
        this.pendingDiffs.set(diff.diff_id, diff);

        const fileName = path.basename(diff.file_path);

        // Create virtual documents for the diff view
        const originalUri = vscode.Uri.parse(
            `apexai-original:${diff.file_path}?diffId=${diff.diff_id}`
        );
        const modifiedUri = vscode.Uri.parse(
            `apexai-modified:${diff.file_path}?diffId=${diff.diff_id}`
        );

        // Register content providers if not already registered
        this.registerContentProviders(diff);

        // Open the diff editor
        const title = `ApexAI: ${fileName} (Original <-> AI Modified)`;
        await vscode.commands.executeCommand('vscode.diff', originalUri, modifiedUri, title);

        // Show accept/reject buttons
        const action = await vscode.window.showInformationMessage(
            `ApexAI: Czy zaakceptować zmiany w ${fileName}?`,
            'Akceptuj',
            'Odrzuć',
            'Dodaj komentarz'
        );

        if (action === 'Akceptuj') {
            await this.applyDiff(diff);
            vscode.window.showInformationMessage(`ApexAI: Zmiany w ${fileName} zaakceptowane`);
        } else if (action === 'Odrzuć') {
            vscode.window.showInformationMessage(`ApexAI: Zmiany w ${fileName} odrzucone`);
        } else if (action === 'Dodaj komentarz') {
            const comment = await vscode.window.showInputBox({
                prompt: 'Dodaj komentarz do poprawki',
                placeHolder: 'Co należy zmienić...',
            });
            if (comment) {
                vscode.window.showInformationMessage(
                    `ApexAI: Komentarz wysłany - "${comment}"`
                );
            }
        }

        this.pendingDiffs.delete(diff.diff_id);
    }

    /**
     * Respond to a diff via the API.
     */
    async respondToDiff(
        diffId: string,
        action: 'accept' | 'reject',
        apiClient: ApiClient
    ): Promise<void> {
        try {
            await apiClient.respondToDiff(diffId, action);
        } catch (error) {
            vscode.window.showErrorMessage(`ApexAI: Failed to send diff response: ${error}`);
        }
    }

    /**
     * Apply the AI-generated changes to the actual file.
     */
    private async applyDiff(diff: DiffData): Promise<void> {
        const workspaceFolders = vscode.workspace.workspaceFolders;
        if (!workspaceFolders) {
            return;
        }

        // Find the file in the workspace
        const fileUri = vscode.Uri.joinPath(workspaceFolders[0].uri, diff.file_path);

        try {
            const encoder = new TextEncoder();
            await vscode.workspace.fs.writeFile(fileUri, encoder.encode(diff.modified_content));

            // Open the modified file
            const doc = await vscode.workspace.openTextDocument(fileUri);
            await vscode.window.showTextDocument(doc);
        } catch (error) {
            vscode.window.showErrorMessage(`ApexAI: Cannot write to ${diff.file_path}: ${error}`);
        }
    }

    /**
     * Register virtual document content providers for diff view.
     */
    private registerContentProviders(diff: DiffData): void {
        // These providers supply the content for the diff editor
        const originalProvider = new (class implements vscode.TextDocumentContentProvider {
            provideTextDocumentContent(): string {
                return diff.original_content;
            }
        })();

        const modifiedProvider = new (class implements vscode.TextDocumentContentProvider {
            provideTextDocumentContent(): string {
                return diff.modified_content;
            }
        })();

        vscode.workspace.registerTextDocumentContentProvider('apexai-original', originalProvider);
        vscode.workspace.registerTextDocumentContentProvider('apexai-modified', modifiedProvider);
    }
}
