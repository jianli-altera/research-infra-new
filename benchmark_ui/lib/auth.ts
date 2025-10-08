import { betterAuth } from 'better-auth';
import { Pool } from 'pg';

const pool = new Pool({
  connectionString: process.env.DATABASE_URL
});

export const auth = betterAuth({
  database: pool,
  trustedOrigins: [
    'http://localhost:3000',
    process.env.NEXT_PUBLIC_APP_URL || 'http://localhost:3000'
  ],
  emailAndPassword: {
    enabled: false // Disable email/password, only use Google OAuth
  },
  socialProviders: {
    google: {
      clientId: process.env.GOOGLE_CLIENT_ID as string,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET as string,
      disableImplicitSignUp: false // Allow users to sign up
    }
  },
  // No email verification needed for internal tool
  emailVerification: {
    sendOnSignUp: false
  }
});
