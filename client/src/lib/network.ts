const LOCAL_ENDINGS = [".local", ".lan", ".home", ".internal", ".intranet", ".localdomain", ".home.arpa", ".box"];

/**
 * Whether the page was opened through an address of the home network: an IP of it, a name
 * without a dot ("tower") or a local ending. The server answers the API description only
 * there (`from_home_network` in web/app.py), so links to it are shown only there.
 */
export function atHome(hostname: string = location.hostname): boolean {
  const name = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(name)) {
    const [a, b] = name.split(".").map(Number);
    return (
      a === 10 || a === 127 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 169 && b === 254)
    );
  }
  if (name.includes(":")) {
    return name === "::1" || /^f[cd]/.test(name) || name.startsWith("fe80");
  }
  return name === "localhost" || !name.includes(".") || LOCAL_ENDINGS.some((ending) => name.endsWith(ending));
}
