/** "jane.doe@example.com" -> "j•••@example.com" (spec §4.7/§4.8). */
export function maskEmail(email: string | null | undefined): string {
  if (!email) return "your email address";
  const at = email.lastIndexOf("@");
  if (at < 1) return "your email address";
  return `${email[0]}•••${email.slice(at)}`;
}
