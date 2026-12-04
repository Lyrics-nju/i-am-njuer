import { scryptSync } from 'node:crypto';

export function passwordDigest(password, salt) {
  return scryptSync(password, salt, 64, {N: 32768, r: 8, p: 1, maxmem: 64 * 1024 * 1024}).toString('hex');
}
