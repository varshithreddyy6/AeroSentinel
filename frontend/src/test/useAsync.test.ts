import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useAsync } from "../hooks/useAsync";

describe("useAsync enabled option", () => {
  it("does not issue a request while disabled and runs when enabled", async () => {
    const load = vi.fn().mockResolvedValue("timeline-data");
    const { result, rerender } = renderHook(
      ({ enabled }: { enabled: boolean }) =>
        useAsync(load, [enabled], { immediate: false, enabled }),
      { initialProps: { enabled: false } }
    );

    expect(load).not.toHaveBeenCalled();
    rerender({ enabled: true });
    await waitFor(() => expect(load).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(result.current.data).toBe("timeline-data"));
  });
});
