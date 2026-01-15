export function apiBase() {
  const v = process.env.NEXT_PUBLIC_API_BASE;
  return v && v.length > 0 ? v : '';
}

export function apiUrl(path: string) {
  const base = apiBase();
  if (!base) return path;
  const p = path.startsWith('/') ? path : `/${path}`;
  return `${base}${p}`;
}
