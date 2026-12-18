export async function getJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  const payload = await response.json();
  if (!payload.ok) throw new Error(payload.error || "接口返回失败");
  return payload;
}
