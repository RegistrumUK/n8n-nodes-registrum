/// <reference types="vite/client" />
import { describe, expect, it } from 'vitest';
import { TRIAL_DAYS } from './trial';

/**
 * Offer copy rots: the trial went 14 -> 60 days (vdmeu/CH-Api#169) while this package still
 * said 14. Customer-visible text may state the trial length only via TRIAL_DAYS, and must
 * never type a call quota. No network on purpose - the live value is checked by hand/CI of
 * the API repo; this test only stops the two from drifting inside this package.
 *
 * Files are loaded through Vite rather than node:fs: n8n's package scanner rejects node:fs,
 * node:path and __dirname even in tests, and ignores inline eslint-disable comments (0.2.0
 * was rejected for exactly that).
 */
const RAW = import.meta.glob<string>(
	['../README.md', '../CHANGELOG.md', './**/*.{ts,json}', '../nodes/**/*.{ts,json}', '!./**/*.test.ts', '!../nodes/**/*.test.ts'],
	{ query: '?raw', import: 'default', eager: true },
);
const TRIAL_FILE = 'credentials/trial.ts';

/** Glob keys are relative to this file; report them relative to the package root. */
function repoPath(key: string): string {
	return key.startsWith('../') ? key.slice(3) : `credentials/${key.slice(2)}`;
}

function copyFiles(): { file: string; lines: string[] }[] {
	return Object.entries(RAW)
		.map(([key, text]) => ({ file: repoPath(key), lines: text.split('\n') }))
		.filter((f) => f.file !== TRIAL_FILE);
}

const HOWTO =
	'This is stale offer copy. The source of truth is GET https://api.registrum.co.uk/v1/plans ' +
	'(signup_trial.days), mirrored by TRIAL_DAYS in credentials/trial.ts. Fix: in TypeScript, ' +
	'interpolate TRIAL_DAYS; in README/CHANGELOG, write the same number as TRIAL_DAYS. ' +
	'Never type a call quota or price - link to /v1/plans instead.';

describe('offer copy', () => {
	it('loads the copy it checks (an empty glob would pass every test below)', () => {
		const files = copyFiles().map((f) => f.file);
		expect(files).toEqual(expect.arrayContaining(['README.md', 'CHANGELOG.md', 'credentials/RegistrumApi.credentials.ts']));
		expect(files.some((f) => f.startsWith('nodes/'))).toBe(true);
		expect(files.some((f) => f.endsWith('.test.ts'))).toBe(false);
	});

	it('states no day count other than TRIAL_DAYS', () => {
		const bad: string[] = [];
		for (const { file, lines } of copyFiles()) {
			lines.forEach((line, i) => {
				for (const m of line.matchAll(/\b(\d+)[- ]days?\b/gi)) {
					if (Number(m[1]) !== TRIAL_DAYS) bad.push(`${file}:${i + 1}: "${m[0]}" in: ${line.trim()}`);
				}
			});
		}
		expect(bad, `${HOWTO}\n${bad.join('\n')}`).toEqual([]);
	});

	it('types no call quota', () => {
		const re = /\b\d[\d,]*\s*(free\s+)?(api\s+)?(calls|lookups|requests)\s*(\/|per|a)\s*(day|month)/i;
		const bad: string[] = [];
		for (const { file, lines } of copyFiles()) {
			lines.forEach((line, i) => {
				if (re.test(line)) bad.push(`${file}:${i + 1}: ${line.trim()}`);
			});
		}
		expect(bad, `${HOWTO}\n${bad.join('\n')}`).toEqual([]);
	});

	it('the credential copy mentions the trial length from the constant', () => {
		const src = RAW['./RegistrumApi.credentials.ts'];
		expect(src).toContain('${TRIAL_DAYS}');
	});
});
