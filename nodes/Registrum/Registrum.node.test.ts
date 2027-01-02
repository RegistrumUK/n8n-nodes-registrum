import { describe, it, expect } from 'vitest';
import pkg from '../../package.json';
import tsconfig from '../../tsconfig.json';
import { Registrum } from './Registrum.node';
import { RegistrumApi } from '../../credentials/RegistrumApi.credentials';

/** The shape this node's operation options actually carry. */
type OperationOption = {
	value: string;
	action?: string;
	routing?: { request?: { method?: string; url?: string } };
};

const description = new Registrum().description;
const credential = new RegistrumApi();

/**
 * n8n rejects a community node for packaging reasons long before anyone judges
 * whether it is useful, and the failures are quiet: a wrong `n8n` path means the
 * node simply never appears. These tests assert the rules from n8n's own
 * verification guidelines so a rename or a new operation cannot break them
 * silently.
 */
describe('package manifest', () => {
	it('is named so n8n will discover it', () => {
		expect(pkg.name.startsWith('n8n-nodes-') || /^@[^/]+\/n8n-nodes-/.test(pkg.name)).toBe(true);
		expect(pkg.keywords).toContain('n8n-community-node-package');
	});

	it('registers the node and credential at their compiled paths', () => {
		expect(pkg.n8n.n8nNodesApiVersion).toBe(1);
		for (const entry of [...pkg.n8n.nodes, ...pkg.n8n.credentials]) {
			expect(entry.startsWith('dist/')).toBe(true);
			expect(entry.endsWith('.js')).toBe(true);
		}
	});

	it('ships no runtime dependencies, which verification forbids', () => {
		const manifest = pkg as Record<string, unknown>;
		expect(manifest.dependencies ?? {}).toEqual({});
		expect(Object.keys(pkg.peerDependencies)).toEqual(['n8n-workflow']);
	});

	it('publishes with public access, or provenance cannot attach', () => {
		// The 0.1.0 publish failed on exactly this: "Can't generate provenance for
		// new or private package, you must set `access` to public." Provenance is
		// what n8n verification requires, so the publish is worthless without it.
		expect(pkg.publishConfig.access).toBe('public');
		expect(pkg.publishConfig.provenance).toBe(true);
	});

	it('carries the metadata verification requires', () => {
		expect(pkg.license).toBe('MIT');
		expect(pkg.files).toContain('dist');
		expect(pkg.homepage).toBeTruthy();
		expect(pkg.author.name).toBeTruthy();
		expect(pkg.repository.url).toContain('github.com');
	});
});

describe('node description', () => {
	it('declares the fields n8n renders the node from', () => {
		expect(description.displayName).toBe('Registrum');
		expect(description.name).toBe('registrum');
		expect(description.subtitle).toBeTruthy();
		expect(description.icon).toEqual({
			light: 'file:registrum.svg',
			dark: 'file:registrum.dark.svg',
		});
		expect(description.requestDefaults?.baseURL).toBe('https://api.registrum.co.uk');
	});

	it('requires the credential it actually authenticates with', () => {
		expect(description.credentials).toEqual([{ name: credential.name, required: true }]);
	});

	it('gives every operation a route, since a declarative node has no execute()', () => {
		const operations = description.properties
			.filter((p) => p.name === 'operation')
			.flatMap((p) => p.options ?? []);

		expect(operations.length).toBeGreaterThan(5);
		for (const option of operations as OperationOption[]) {
			expect(option.routing?.request?.method, `${option.value} has no method`).toBe('GET');
			const url = option.routing?.request?.url as string;
			expect(url, `${option.value} has no url`).toBeTruthy();
			// A literal path, or an expression - anything else silently hits baseURL.
			expect(url.startsWith('/') || url.startsWith('=/')).toBe(true);
			expect(option.action, `${option.value} has no action label`).toBeTruthy();
		}
	});

	it('asks for a company number on every operation that interpolates one', () => {
		const operations = description.properties
			.filter((p) => p.name === 'operation')
			.flatMap((p) => p.options ?? []) as OperationOption[];

		const needsNumber = operations
			.filter((o) => String(o.routing?.request?.url).includes('$parameter.companyNumber'))
			.map((o) => o.value as string);

		const field = description.properties.find((p) => p.name === 'companyNumber');
		expect(field, 'no companyNumber field').toBeTruthy();
		const shownFor = field!.displayOptions?.show?.operation as string[];
		for (const operation of needsNumber) {
			expect(shownFor, `companyNumber is hidden for ${operation}`).toContain(operation);
		}
	});
});

describe('credential', () => {
	it('sends the key in the header the API actually reads', () => {
		expect(credential.authenticate.properties.headers).toEqual({
			'X-API-Key': '={{$credentials.authMode === "email" ? $credentials.trialKey : $credentials.apiKey}}',
		});
	});

	it('hides the key in the UI', () => {
		const apiKey = credential.properties.find((p) => p.name === 'apiKey');
		expect(apiKey?.typeOptions?.password).toBe(true);
	});

	it('tests the credential without spending a company lookup', () => {
		// /v1/usage is authenticated but reads our own counters. A test pointed at
		// a company lookup would spend one of the user's monthly calls, and one
		// upstream Companies House call, every time they press Save.
		expect(credential.test.request.url).toBe('/v1/usage');
	});
});

describe('build config', () => {
	it('never builds incrementally, which ships an empty package on a second build', () => {
		// `n8n-node build` empties dist/ and then runs tsc. With `incremental`, tsc
		// trusts its .tsbuildinfo cache, decides nothing changed, and emits no
		// JavaScript - dist/ ends up holding only the SVGs and the build still
		// reports success. Found 2026-10-01 packing 0.2.0 for a live test.
		const options = tsconfig.compilerOptions as Record<string, unknown>;
		expect(options.incremental ?? false).toBe(false);
		expect(options.tsBuildInfoFile).toBeUndefined();
	});
});

describe('read scanned accounts option', () => {
	const option = description.properties.find((p) => p.name === 'readScannedAccounts');

	it('is a switch on Get Financials only, off unless the user turns it on', () => {
		expect(option, 'no readScannedAccounts field').toBeTruthy();
		expect(option!.type).toBe('boolean');
		expect(option!.default).toBe(false);
		expect(option!.displayOptions?.show).toEqual({
			resource: ['company'],
			operation: ['financials'],
		});
	});

	it('sends scanned=true when on, and no scanned parameter at all when off', () => {
		// undefined, not false: n8n applies `send` even when the switch is off, and
		// the HTTP client drops an undefined query parameter. A plain `$value` would
		// add scanned=false to every request existing workflows already make.
		expect(option!.routing).toEqual({
			send: { type: 'query', property: 'scanned', value: '={{ $value || undefined }}' },
		});
	});

	it('tells the user which keys it needs and what it costs', () => {
		expect(option!.description).toMatch(/trial, Accounts, Pro or Enterprise/);
		expect(option!.description).toMatch(/1 credit, like any other/);
	});

	it('sets no request timeout short enough to cut off a scan being read', () => {
		// n8n applies 300 seconds when the node sets none. A first read of a scan
		// can take around 20 seconds to answer.
		const operations = description.properties
			.filter((p) => p.name === 'operation')
			.flatMap((p) => p.options ?? []) as Array<{ routing?: { request?: { timeout?: number } } }>;
		const timeouts = [description.requestDefaults, ...operations.map((o) => o.routing?.request)]
			.map((request) => (request as { timeout?: number } | undefined)?.timeout)
			.filter((timeout) => timeout !== undefined);

		for (const timeout of timeouts) expect(timeout).toBeGreaterThan(25_000);
	});
});
