/** @vitest-environment jsdom */
// landing/app/hoy/page.test.tsx — Hoy no se sirve en producción.

import { afterEach, describe, expect, it, vi } from "vitest";

const { notFoundSpy } = vi.hoisted(() => ({
  notFoundSpy: vi.fn(() => {
    throw new Error("NEXT_NOT_FOUND");
  }),
}));
vi.mock("next/navigation", () => ({ notFound: notFoundSpy }));
vi.mock("next/font/google", () => ({
  Funnel_Display: () => ({ variable: "titulares" }),
  Funnel_Sans: () => ({ variable: "lectura" }),
}));

import PaginaHoy, { metadata } from "./page";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("Página Hoy", () => {
  it("responde 404 en producción", async () => {
    vi.stubEnv("NODE_ENV", "production");
    await expect(PaginaHoy()).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("se ve en desarrollo", async () => {
    vi.stubEnv("NODE_ENV", "development");
    expect(await PaginaHoy()).toBeTruthy();
    expect(notFoundSpy).not.toHaveBeenCalled();
  });

  it("queda fuera de los buscadores", () => {
    expect(metadata.robots).toEqual({ index: false, follow: false });
  });
});
