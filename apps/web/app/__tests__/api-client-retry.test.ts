import { describe, expect, it, vi } from "vitest";
import { createColdStartFetch } from "~/lib/api/client";

describe("createColdStartFetch", () => {
  it("retries GET Request instances across 502 and 503 responses until 200", async () => {
    const mockFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response("Bad Gateway", { status: 502 }))
      .mockResolvedValueOnce(new Response("Service Unavailable", { status: 503 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ status: "ok" }), { status: 200 }));

    const wrapped = createColdStartFetch(mockFetch, [0, 0, 0]);
    const resp = await wrapped(new Request("https://api.example.com/health", { method: "GET" }));

    expect(resp.status).toBe(200);
    expect(mockFetch).toHaveBeenCalledTimes(3);
  });

  it("retries GET requests after transient network errors", async () => {
    const mockFetch = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    const wrapped = createColdStartFetch(mockFetch, [0, 0, 0]);
    const resp = await wrapped("https://api.example.com/api/diagnostics/data-status", {
      method: "GET",
    });

    expect(resp.status).toBe(200);
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it("never retries POST requests on 503", async () => {
    const mockFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValue(new Response("Unavailable", { status: 503 }));

    const wrapped = createColdStartFetch(mockFetch, [0, 0, 0]);
    const resp = await wrapped(
      new Request("https://api.example.com/api/portfolio/el-nino/simulate", {
        method: "POST",
        body: "{}",
      }),
    );

    expect(resp.status).toBe(503);
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("does not retry GET requests on 403, 404, or 500", async () => {
    for (const status of [403, 404, 500]) {
      const mockFetch = vi.fn<typeof fetch>().mockResolvedValue(new Response("err", { status }));
      const wrapped = createColdStartFetch(mockFetch, [0, 0, 0]);
      const resp = await wrapped("https://api.example.com/api/households/HH_9999");

      expect(resp.status).toBe(status);
      expect(mockFetch).toHaveBeenCalledTimes(1);
    }
  });

  it("aborts immediately without retrying when AbortSignal is triggered", async () => {
    const controller = new AbortController();
    const mockFetch = vi.fn<typeof fetch>().mockImplementation(async () => {
      controller.abort();
      return new Response("Service Unavailable", { status: 503 });
    });

    const wrapped = createColdStartFetch(mockFetch, [100, 100, 100]);
    await expect(
      wrapped(
        new Request("https://api.example.com/health", {
          method: "GET",
          signal: controller.signal,
        }),
      ),
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(mockFetch).toHaveBeenCalledTimes(1);
  });
});
