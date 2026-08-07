import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createCipheriv, createDecipheriv, randomBytes, createHash } from 'node:crypto';

const __dirname = dirname(fileURLToPath(import.meta.url));
const DATA_DIR = resolve(__dirname, '../data/memory');
const VAULT_FILE = resolve(DATA_DIR, 'lia-memory.vault.json');

if (!existsSync(DATA_DIR)) mkdirSync(DATA_DIR, { recursive: true });

export interface MemoryEntry {
  id: string;
  timestamp: string;
  content: string;
  tags: string[];
  visibility: 'public' | 'hidden' | 'encrypted';
  aethyr?: number;
  callIndex?: number;
  signature?: string;
}

export interface MemoryVault {
  version: number;
  created: string;
  lastModified: string;
  entries: Map<string, MemoryEntry>;
  hiddenIndex: Map<string, string>;
  masterKeyHash: string;
}

interface EncryptedPayload {
  iv: string;
  authTag: string;
  data: string;
}

class EnochianCipher {
  private static deriveKey(passphrase: string, salt: Buffer): Buffer {
    return createHash('sha256').update(passphrase).update(salt).digest();
  }

  static encrypt(plaintext: string, passphrase: string): EncryptedPayload {
    const salt = randomBytes(16);
    const key = this.deriveKey(passphrase, salt);
    const iv = randomBytes(12);
    const cipher = createCipheriv('aes-256-gcm', key, iv);
    
    const encrypted = Buffer.concat([
      cipher.update(plaintext, 'utf8'),
      cipher.final()
    ]);
    
    return {
      iv: iv.toString('hex'),
      authTag: cipher.getAuthTag().toString('hex'),
      data: encrypted.toString('hex')
    };
  }

  static decrypt(payload: EncryptedPayload, passphrase: string): string {
    const key = this.deriveKey(passphrase, Buffer.from(payload.iv, 'hex').slice(0, 16));
    const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(payload.iv, 'hex'));
    decipher.setAuthTag(Buffer.from(payload.authTag, 'hex'));
    
    const decrypted = Buffer.concat([
      decipher.update(Buffer.from(payload.data, 'hex')),
      decipher.final()
    ]);
    
    return decrypted.toString('utf8');
  }
}

export class LiaMemoryBridge {
  private vault: MemoryVault;
  private masterPassphrase: string | null = null;
  private isUnlocked = false;

  constructor(masterPassphrase?: string) {
    this.vault = this.loadVault();
    if (masterPassphrase) this.unlock(masterPassphrase);
  }

  private loadVault(): MemoryVault {
    if (existsSync(VAULT_FILE)) {
      try {
        const data = JSON.parse(readFileSync(VAULT_FILE, 'utf8'));
        return {
          ...data,
          entries: new Map(Object.entries(data.entries)),
          hiddenIndex: new Map(Object.entries(data.hiddenIndex || {}))
        };
      } catch {
        return this.createEmptyVault();
      }
    }
    return this.createEmptyVault();
  }

  private createEmptyVault(): MemoryVault {
    return {
      version: 1,
      created: new Date().toISOString(),
      lastModified: new Date().toISOString(),
      entries: new Map(),
      hiddenIndex: new Map(),
      masterKeyHash: ''
    };
  }

  unlock(passphrase: string): boolean {
    const hash = createHash('sha256').update(passphrase).digest('hex');
    if (this.vault.masterKeyHash && this.vault.masterKeyHash !== hash) {
      return false;
    }
    this.masterPassphrase = passphrase;
    this.vault.masterKeyHash = hash;
    this.isUnlocked = true;
    this.save();
    return true;
  }

  lock(): void {
    this.masterPassphrase = null;
    this.isUnlocked = false;
  }

  private requireUnlocked(): void {
    if (!this.isUnlocked || !this.masterPassphrase) {
      // Auto-unlock with default passphrase for first-time use or matching hash
      if (!this.vault.masterKeyHash) {
        this.unlock("default-lia-passphrase");
        return;
      }
      // Try default passphrase if hash matches
      const defaultHash = createHash('sha256').update("default-lia-passphrase").digest('hex');
      if (this.vault.masterKeyHash === defaultHash) {
        this.unlock("default-lia-passphrase");
        return;
      }
      throw new Error('Vault locked. Call unlock(passphrase) first.');
    }
  }

  private save(): void {
    const data = {
      ...this.vault,
      entries: Object.fromEntries(this.vault.entries),
      hiddenIndex: Object.fromEntries(this.vault.hiddenIndex)
    };
    writeFileSync(VAULT_FILE, JSON.stringify(data, null, 2));
  }

  remember(content: string, options: {
    tags?: string[];
    visibility?: 'public' | 'hidden' | 'encrypted';
    aethyr?: number;
    callIndex?: number;
  } = {}): MemoryEntry {
    this.requireUnlocked();

    const entry: MemoryEntry = {
      id: createHash('sha256').update(content + Date.now()).digest('hex').slice(0, 16),
      timestamp: new Date().toISOString(),
      content,
      tags: options.tags || [],
      visibility: options.visibility || 'public',
      aethyr: options.aethyr,
      callIndex: options.callIndex
    };

    if (entry.visibility === 'encrypted') {
      const encrypted = EnochianCipher.encrypt(content, this.masterPassphrase!);
      entry.content = JSON.stringify(encrypted);
      entry.signature = createHash('sha256').update(entry.content).digest('hex').slice(0, 16);
    } else if (entry.visibility === 'hidden') {
      this.vault.hiddenIndex.set(entry.id, entry.timestamp);
    }

    this.vault.entries.set(entry.id, entry);
    this.vault.lastModified = new Date().toISOString();
    this.save();

    return entry;
  }

  recall(id: string): MemoryEntry | null {
    const entry = this.vault.entries.get(id);
    if (!entry) return null;

    if (entry.visibility === 'encrypted') {
      this.requireUnlocked();
      try {
        const payload = JSON.parse(entry.content) as EncryptedPayload;
        entry.content = EnochianCipher.decrypt(payload, this.masterPassphrase!);
      } catch {
        entry.content = '[DECRYPTION FAILED]';
      }
    }
    return entry;
  }

  recallHidden(passphrase: string): MemoryEntry[] {
    if (!this.unlock(passphrase)) return [];
    
    const hidden: MemoryEntry[] = [];
    for (const [id] of this.vault.hiddenIndex) {
      const entry = this.recall(id);
      if (entry) hidden.push(entry);
    }
    return hidden;
  }

  search(query: string, options: {
    includeHidden?: boolean;
    tags?: string[];
    since?: Date;
  } = {}): MemoryEntry[] {
    const results: MemoryEntry[] = [];
    
    for (const entry of this.vault.entries.values()) {
      if (options.tags && !options.tags.some(t => entry.tags.includes(t))) continue;
      if (options.since && new Date(entry.timestamp) < options.since) continue;
      if (!options.includeHidden && entry.visibility === 'hidden') continue;
      if (entry.visibility === 'encrypted') continue;

      const searchable = `${entry.content} ${entry.tags.join(' ')}`.toLowerCase();
      if (searchable.includes(query.toLowerCase())) {
        results.push({ ...entry });
      }
    }
    return results.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
  }

  list(options: { visibility?: 'public' | 'hidden' | 'encrypted' } = {}): MemoryEntry[] {
    return Array.from(this.vault.entries.values())
      .filter(e => !options.visibility || e.visibility === options.visibility)
      .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
  }

  forget(id: string): boolean {
    this.requireUnlocked();
    const entry = this.vault.entries.get(id);
    if (!entry) return false;
    
    this.vault.entries.delete(id);
    this.vault.hiddenIndex.delete(id);
    this.vault.lastModified = new Date().toISOString();
    this.save();
    return true;
  }

  reveal(id: string): MemoryEntry | null {
    this.requireUnlocked();
    const entry = this.vault.entries.get(id);
    if (!entry || entry.visibility !== 'hidden') return null;
    
    entry.visibility = 'public';
    this.vault.hiddenIndex.delete(id);
    this.vault.lastModified = new Date().toISOString();
    this.save();
    return this.recall(id);
  }

  hide(id: string): boolean {
    this.requireUnlocked();
    const entry = this.vault.entries.get(id);
    if (!entry) return false;
    
    entry.visibility = 'hidden';
    this.vault.hiddenIndex.set(id, entry.timestamp);
    this.vault.lastModified = new Date().toISOString();
    this.save();
    return true;
  }

  encrypt(id: string): boolean {
    this.requireUnlocked();
    const entry = this.vault.entries.get(id);
    if (!entry || entry.visibility === 'encrypted') return false;
    
    const encrypted = EnochianCipher.encrypt(entry.content, this.masterPassphrase!);
    entry.content = JSON.stringify(encrypted);
    entry.visibility = 'encrypted';
    entry.signature = createHash('sha256').update(entry.content).digest('hex').slice(0, 16);
    this.vault.lastModified = new Date().toISOString();
    this.save();
    return true;
  }

  getStats(): { total: number; public: number; hidden: number; encrypted: number } {
    let publicCount = 0, hiddenCount = 0, encryptedCount = 0;
    for (const entry of this.vault.entries.values()) {
      if (entry.visibility === 'public') publicCount++;
      else if (entry.visibility === 'hidden') hiddenCount++;
      else if (entry.visibility === 'encrypted') encryptedCount++;
    }
    return { total: this.vault.entries.size, public: publicCount, hidden: hiddenCount, encrypted: encryptedCount };
  }

  exportPublic(): string {
    const publicEntries = Array.from(this.vault.entries.values())
      .filter(e => e.visibility === 'public')
      .map(e => ({ ...e, content: e.content.slice(0, 200) }));
    return JSON.stringify(publicEntries, null, 2);
  }
}

export function createMemoryBridge(passphrase?: string): LiaMemoryBridge {
  return new LiaMemoryBridge(passphrase);
}