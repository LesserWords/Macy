/** Limits of a new password, as in `engine/passwords.py`. The server decides. */
export const PASSWORD_LENGTH = { min: 12, max: 256 };

export function passwordFits(password: string): boolean {
  const length = [...password].length; // characters, as the server counts them
  return password.trim() !== "" && length >= PASSWORD_LENGTH.min && length <= PASSWORD_LENGTH.max;
}
