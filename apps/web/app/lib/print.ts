/**
 * Triggers native browser print / Save-as-PDF with a clean household filename
 * and restores the previous document title once printing finishes.
 */
export function exportHouseholdPdf(householdId: string): void {
  if (typeof window === "undefined" || typeof document === "undefined") return;

  const previousTitle = document.title;
  const safeId = householdId.replace(/[^A-Za-z0-9_-]/g, "_");
  let restored = false;

  const restoreTitle = () => {
    if (restored) return;
    restored = true;
    document.title = previousTitle;
    window.removeEventListener("afterprint", restoreTitle);
  };

  document.title = `EnergiQ_Ficha_${safeId}`;
  window.addEventListener("afterprint", restoreTitle, { once: true });

  try {
    window.print();
  } finally {
    window.setTimeout(restoreTitle, 1000);
  }
}
