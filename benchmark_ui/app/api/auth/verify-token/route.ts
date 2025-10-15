import { env } from '@/lib/env';
import { jwtVerify } from 'jose';
import { NextResponse } from 'next/server';

/**
 * Verifies JWT token from Shortcut auth and extracts user information
 * @returns User data (id, email, name) or error
 */
export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { token } = body;

    if (!token) {
      return NextResponse.json({ error: 'Token required' }, { status: 400 });
    }

    // Check if JWT secret is configured
    if (!env.JWT_SECRET_BACKEND_AUTH) {
      console.error('[verify-token] JWT_SECRET_BACKEND_AUTH is not configured');
      return NextResponse.json(
        { error: 'Authentication not configured. Please set JWT_SECRET_BACKEND_AUTH.' },
        { status: 500 }
      );
    }

    // Create JWT secret from environment variable
    const secret = new TextEncoder().encode(env.JWT_SECRET_BACKEND_AUTH);

    try {
      // Verify JWT token
      const { payload } = await jwtVerify(token, secret, {
        audience: 'longcut-backend'
      });

      // Extract user information from token payload
      const user = {
        id: payload.sub as string,
        email: payload.email as string,
        name: payload.name as string
      };

      console.log('[verify-token] Token verified for user:', user.email);
      return NextResponse.json(user);
    } catch (jwtError) {
      console.error('[verify-token] JWT verification failed:', jwtError);
      return NextResponse.json({ error: 'Invalid token' }, { status: 401 });
    }
  } catch (error) {
    console.error('[verify-token] Error processing request:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}
