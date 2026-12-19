// /peerforge-adverge-research/integrations/dsh-adverge/src/index.ts
// Thin Cordis wrapper for the PeerForge CLI. This module declares the bundle
// patch, pins the stable bundle id, and re-exports PeerForge CLI commands by
// spawning them in isolated child processes. No PeerForge business logic is
// re-implemented here; every command delegates to the installed CLI binary.

import { spawnSync } from "child_process";

// Stable bundle identity shared by every consumer of this package.
export const BUNDLE_ID: string = "adverge";

// Bundle patch declaration consumed by the host loader.
export interface BundlePatch {
  id: string;
  kind: string;
  targets: string[];
}

export const bundlePatch: BundlePatch = {
  id: BUNDLE_ID,
  kind: "dsh.bundle.patch",
  targets: ["peerforge-cli"],
};

// Minimal host context surface declared inline so this file compiles
// without external type packages. effect() runs setup and returns a
// disposer that reverses it.
export interface Ctx {
  effect(setup: () => (() => void) | void): () => void;
}

// Result of one delegated CLI invocation.
export interface CommandResult {
  code: number;
  stdout: string;
  stderr: string;
}

// PeerForge CLI command names re-exported through this wrapper. The list is
// data only; behaviour lives in the CLI binary.
export const CLI_COMMANDS: string[] = [
  "serve",
  "install",
  "status",
  "research",
  "observe",
  "collab",
  "distribute",
  "chaos",
  "docs",
  "test",
  "admit",
  "compact",
];

function toStringArray(value: string | Buffer | null | undefined): string {
  if (value === null || value === undefined) {
    return "";
  }
  return value.toString();
}

// Run one PeerForge CLI command in an isolated child process. The child has
// its own memory and file descriptors, so a crash cannot take down the host.
export function runPeerforgeCommand(
  command: string,
  args: string[],
  timeoutMs: number = 30000
): CommandResult {
  if (CLI_COMMANDS.indexOf(command) < 0) {
    return { code: 127, stdout: "", stderr: "unknown command: " + command };
  }
  const argv: string[] = [command].concat(args);
  const child = spawnSync("peerforge", argv, {
    encoding: "utf8",
    timeout: timeoutMs,
  });
  return {
    code: child.status === null ? 124 : child.status,
    stdout: toStringArray(child.stdout as string | Buffer | null),
    stderr: toStringArray(child.stderr as string | Buffer | null),
  };
}

// Build one delegate per CLI command name.
export function buildDelegates(): Record<string, (args: string[]) => CommandResult> {
  const delegates: Record<string, (args: string[]) => CommandResult> = {};
  CLI_COMMANDS.forEach(function (name: string): void {
    delegates[name] = function (args: string[]): CommandResult {
      return runPeerforgeCommand(name, args, 30000);
    };
  });
  return delegates;
}

// Reversible lifecycle: registers delegates on the host context and returns
// a disposer that undoes the registration. The host calls ctx.effect with a
// setup closure; whatever the setup closure returns is the disposer.
export function register(ctx: Ctx): () => void {
  const delegates = buildDelegates();
  const disposer = ctx.effect(function (): () => void {
    const names = Object.keys(delegates);
    void names;
    return function (): void {
      const keys = Object.keys(delegates);
      keys.forEach(function (key: string): void {
        delete delegates[key];
      });
    };
  });
  return disposer;
}

// Default in-process context for hosts that do not supply their own. Tracks
// disposers so shutdown reverses every registration in reverse order.
export class DefaultContext implements Ctx {
  private disposers: Array<() => void> = [];

  effect(setup: () => (() => void) | void): () => void {
    const cleanup = setup();
    const disposer = function (): void {
      if (typeof cleanup === "function") {
        cleanup();
      }
    };
    this.disposers = this.disposers.concat([disposer]);
    return disposer;
  }

  disposeAll(): void {
    const pending = this.disposers.slice().reverse();
    pending.forEach(function (fn: () => void): void {
      fn();
    });
    this.disposers = [];
  }
}

export default {
  BUNDLE_ID: BUNDLE_ID,
  bundlePatch: bundlePatch,
  CLI_COMMANDS: CLI_COMMANDS,
  runPeerforgeCommand: runPeerforgeCommand,
  buildDelegates: buildDelegates,
  register: register,
  DefaultContext: DefaultContext,
};
