import { ssoClient } from '@better-auth/sso/client';
import { polarClient } from '@polar-sh/better-auth';
import { twoFactorClient } from 'better-auth/client/plugins';
import { createAuthClient } from 'better-auth/react';

export const authClient = createAuthClient({
  plugins: [polarClient(), twoFactorClient(), ssoClient()]
  //baseURL: env.NEXT_PUBLIC_APP_URL,
});

type AuthClient = typeof authClient & {
  checkout: {
    create: (options: { slug: string }) => Promise<{
      data: {
        checkoutUrl: string;
        checkoutId: string;
      };
    }>;
  };
};

export const {
  signIn,
  signOut,
  signUp,
  useSession,
  checkout,
  customer,
  usage,
  requestPasswordReset,
  resetPassword,
  sendVerificationEmail,
  verifyEmail,
  sso,
  twoFactor
} = authClient as AuthClient;
