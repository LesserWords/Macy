/** Limits of a new password, for the hint and an early check. The server decides (`engine/passwords.py`). */
export const PASSWORD_LENGTH = { min: 12, max: 256 };

export function passwordFits(password: string): boolean {
  const length = [...password].length; // characters, as the server counts them
  return password.trim() !== "" && length >= PASSWORD_LENGTH.min && length <= PASSWORD_LENGTH.max;
}
