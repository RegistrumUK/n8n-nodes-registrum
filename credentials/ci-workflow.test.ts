/// <reference types="vite/client" />
import { describe, expect, it } from 'vitest';

/**
 * Guard tests only protect us if CI runs them and a red default branch is heard
 * (vdmeu/CH-Api#169, #174). This asserts the workflow still does both.
 */
// Loaded through Vite rather than node:fs: n8n's package scanner rejects node:fs, node:path and
// __dirname even in tests, and ignores inline eslint-disable comments (0.2.0 was rejected).
const CI = Object.values(
	import.meta.glob<string>('../.github/workflows/ci.yml', { query: '?raw', import: 'default', eager: true }),
)[0];

describe('ci.yml', () => {
	it('runs npm test', () => {
		expect(CI).toMatch(/run:\s*'?npm test'?\s*$/m);
	});

	it('triggers on pushes to the real default branch', () => {
		expect(CI).toMatch(/push:\s*\n\s*branches:\s*\n\s*- master/);
	});

	it('alerts Telegram when the default branch is red', () => {
		expect(CI).toContain("failure() && github.ref == 'refs/heads/master'");
		expect(CI).toContain('api.telegram.org');
		expect(CI).toContain('secrets.TELEGRAM_BOT_TOKEN');
		expect(CI).toContain('secrets.TELEGRAM_CRITICAL_CHAT_ID');
	});
});
