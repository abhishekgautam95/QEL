import { PqcWalletKeypair } from '../types';

const WOTS_W = 16;
const WOTS_MSG_CHAINS = 64;
const WOTS_CSUM_CHAINS = 3;
const WOTS_TOTAL_CHAINS = WOTS_MSG_CHAINS + WOTS_CSUM_CHAINS; // 67 chains

function bytesToHex(buf: ArrayBuffer | Uint8Array): string {
  const arr = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let out = '';
  for (let i = 0; i < arr.length; i++) {
    out += arr[i].toString(16).padStart(2, '0');
  }
  return out;
}

function randomHex(numBytes: number): string {
  const buf = new Uint8Array(numBytes);
  window.crypto.getRandomValues(buf);
  return bytesToHex(buf);
}

async function sha256Hex(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const digest = await window.crypto.subtle.digest('SHA-256', data);
  return bytesToHex(digest);
}

async function wotsMsgDigits(message: string): Promise<number[]> {
  const digestHex = await sha256Hex(message);
  const msgDigits: number[] = [];
  let csum = 0;
  for (let i = 0; i < digestHex.length; i++) {
    const d = parseInt(digestHex[i], 16);
    msgDigits.push(d);
    csum += WOTS_W - 1 - d;
  }
  const csumHex = csum.toString(16).padStart(3, '0');
  const csumDigits = [
    parseInt(csumHex[0], 16),
    parseInt(csumHex[1], 16),
    parseInt(csumHex[2], 16),
  ];
  return [...msgDigits, ...csumDigits];
}

async function wotsChain(
  xHex: string,
  start: number,
  steps: number,
  pubSeed: string,
  chainIdx: number
): Promise<string> {
  let cur = xHex;
  for (let step = start; step < start + steps; step++) {
    cur = await sha256Hex(`WOTS16:${pubSeed}:${chainIdx}:${step}:${cur}`);
  }
  return cur;
}

/**
 * Attempt real hardware WebAuthn platform biometric ceremony (TouchID / Windows Hello / Passkey)
 * when available in a secure context; falls back cleanly to WebCrypto software enclave in dev/HTTP.
 */
export async function authenticateHardwareEnclave(): Promise<{
  mode: 'webauthn-hardware' | 'webcrypto-local';
  credentialId?: string;
}> {
  try {
    if (
      window.isSecureContext &&
      typeof window.PublicKeyCredential !== 'undefined' &&
      await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()
    ) {
      const challenge = new Uint8Array(32);
      window.crypto.getRandomValues(challenge);
      const userId = new Uint8Array(16);
      window.crypto.getRandomValues(userId);
      const cred = (await navigator.credentials.create({
        publicKey: {
          challenge,
          rp: { name: 'QEL Keystone Enclave' },
          user: {
            id: userId,
            name: 'weaver@qel.local',
            displayName: 'QEL Keystone Operator',
          },
          pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
          authenticatorSelection: {
            authenticatorAttachment: 'platform',
            userVerification: 'preferred',
          },
          timeout: 25000,
        },
      })) as PublicKeyCredential | null;

      if (cred) {
        return {
          mode: 'webauthn-hardware',
          credentialId: bytesToHex(cred.rawId).slice(0, 24),
        };
      }
    }
  } catch {
    // User canceled or headless environment without platform biometric authenticator
  }
  return { mode: 'webcrypto-local' };
}

/**
 * Generate a bit-for-bit compatible Winternitz WOTS+-SHA256 Post-Quantum Keypair
 * matching `server/app/crypto.py` (core hash-chain primitive of NIST FIPS 205 SLH-DSA).
 */
export async function pqcGenerateKeypair(
  enclaveMode: 'webauthn-hardware' | 'webcrypto-local' = 'webcrypto-local',
  credentialId?: string
): Promise<PqcWalletKeypair> {
  const secretSeed = randomHex(32);
  const pubSeed = randomHex(16);
  const pkEnds: string[] = [];

  for (let i = 0; i < WOTS_TOTAL_CHAINS; i++) {
    const skI = await sha256Hex(`WOTS16-SK:${secretSeed}:${pubSeed}:${i}`);
    pkEnds.push(await wotsChain(skI, 0, WOTS_W - 1, pubSeed, i));
  }
  const pkDigest = await sha256Hex(pkEnds.join(':'));

  return {
    algorithm: 'WOTS+-SHA256',
    secretSeed,
    pubSeed,
    publicKey: `${pubSeed}:${pkDigest}`,
    enclaveMode,
    credentialId,
  };
}

/**
 * Sign a canonical QEL channel transfer intent using 67 WOTS+-SHA256 hash chains.
 */
export async function pqcSignTransferIntent(
  senderId: string,
  recipientId: string,
  amount: number,
  keypair: PqcWalletKeypair
): Promise<{ message: string; signature: string[]; publicKey: string }> {
  const nonce = randomHex(8);
  const message = `QEL-TRANSFER:${senderId}:${recipientId}:${amount.toFixed(4)}:${nonce}`;
  const digits = await wotsMsgDigits(message);
  const signature: string[] = [];

  for (let i = 0; i < WOTS_TOTAL_CHAINS; i++) {
    const skI = await sha256Hex(`WOTS16-SK:${keypair.secretSeed}:${keypair.pubSeed}:${i}`);
    signature.push(await wotsChain(skI, 0, digits[i], keypair.pubSeed, i));
  }

  return {
    message,
    signature,
    publicKey: keypair.publicKey,
  };
}
