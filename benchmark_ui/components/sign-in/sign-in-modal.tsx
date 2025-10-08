'use client';

import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Icons } from '@/components/ui/icons';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { signIn, signUp } from '@/lib/auth-client';
import { Loader2 } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

interface SignInModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export default function SignInModal({ open, onOpenChange }: SignInModalProps) {
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState('');
  const [showEmailOptions, setShowEmailOptions] = useState(false);
  const [isSignUp, setIsSignUp] = useState(true);
  const router = useRouter();

  // Form state
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [rememberMe, setRememberMe] = useState(false);

  const handleGoogleAuth = async () => {
    setError('');
    await signIn.social(
      {
        provider: 'google',
        callbackURL: '/'
      },
      {
        onRequest: () => {
          setGoogleLoading(true);
        },
        onSuccess: () => {
          router.refresh();
        },
        onError: (ctx: any) => {
          setError(ctx.error.message);
          setGoogleLoading(false);
        }
      }
    );
  };

  const handleEmailAuth = async () => {
    setError('');

    if (isSignUp) {
      if (password !== passwordConfirmation) {
        setError('Passwords do not match');
        return;
      }

      await signUp.email({
        email,
        password,
        name: `${firstName} ${lastName}`,
        callbackURL: '/',
        fetchOptions: {
          onRequest: () => {
            setLoading(true);
          },
          onResponse: () => {
            setLoading(false);
          },
          onError: (ctx: any) => {
            setError(ctx.error.message);
            setLoading(false);
          },
          onSuccess: async () => {
            setLoading(false);
            onOpenChange(false);
            router.push('/');
          }
        }
      });
    } else {
      setLoading(true);
      await signIn.email(
        {
          email,
          password,
          callbackURL: '/'
        },
        {
          onRequest: () => {
            setLoading(true);
          },
          onSuccess: () => {
            setLoading(false);
            onOpenChange(false);
            router.refresh();
          },
          onError: (ctx: any) => {
            setError(ctx.error.message);
            setLoading(false);
          }
        }
      );
    }
  };

  const resetForm = () => {
    setEmail('');
    setPassword('');
    setFirstName('');
    setLastName('');
    setPasswordConfirmation('');
    setRememberMe(false);
    setError('');
  };

  const toggleMode = () => {
    setIsSignUp(!isSignUp);
    resetForm();
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="rounded-xl border border-gray-200 overflow-auto bg-white p-6 shadow-xl sm:max-w-md max-h-[90vh]">
        <DialogHeader className="mb-6 text-center">
          <DialogTitle className="text-center text-xl font-semibold text-gray-900">
            Benchmark Dashboard
          </DialogTitle>
          <DialogDescription className="mt-2 text-center text-sm text-gray-600">
            Sign in to your account or create a new one
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {showEmailOptions ? (
            /* Full-screen Email Section */
            <div className="space-y-4">
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setShowEmailOptions(false);
                  resetForm();
                }}
                className="mb-2 h-auto px-0 text-sm text-gray-600 hover:text-gray-800"
              >
                ← Back to all options
              </Button>

              {/* Email/Password Toggle */}
              <Tabs value={isSignUp ? 'signUp' : 'signIn'} className="w-full">
                <TabsList className="w-full">
                  <TabsTrigger value="signIn" onClick={() => !isSignUp || toggleMode()}>
                    Sign In
                  </TabsTrigger>
                  <TabsTrigger value="signUp" onClick={() => isSignUp || toggleMode()}>
                    Sign Up
                  </TabsTrigger>
                </TabsList>
              </Tabs>

              {/* Email Form */}
              <div className="space-y-4">
                {isSignUp && (
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2">
                      <Label htmlFor="first-name">First name</Label>
                      <Input
                        id="first-name"
                        placeholder="Max"
                        value={firstName}
                        onChange={(e) => setFirstName(e.target.value)}
                        required
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="last-name">Last name</Label>
                      <Input
                        id="last-name"
                        placeholder="Robinson"
                        value={lastName}
                        onChange={(e) => setLastName(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                )}

                <div className="space-y-2">
                  <Label htmlFor="email">Email</Label>
                  <Input
                    id="email"
                    type="email"
                    placeholder="m@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="password">Password</Label>
                  <Input
                    id="password"
                    type="password"
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete={isSignUp ? 'new-password' : 'current-password'}
                    required
                  />
                </div>

                {isSignUp && (
                  <div className="space-y-2">
                    <Label htmlFor="password-confirmation">Confirm Password</Label>
                    <Input
                      id="password-confirmation"
                      type="password"
                      placeholder="Confirm Password"
                      value={passwordConfirmation}
                      onChange={(e) => setPasswordConfirmation(e.target.value)}
                      autoComplete="new-password"
                      required
                    />
                  </div>
                )}

                {!isSignUp && (
                  <div className="flex items-center space-x-2">
                    <Checkbox
                      id="remember"
                      checked={rememberMe}
                      onCheckedChange={(checked) => setRememberMe(checked as boolean)}
                    />
                    <Label htmlFor="remember" className="text-sm">
                      Remember me
                    </Label>
                  </div>
                )}

                <Button
                  type="submit"
                  className="bg-excelgreen hover:bg-excelgreen/80 w-full font-medium text-white"
                  disabled={loading || googleLoading}
                  onClick={handleEmailAuth}
                >
                  {loading ? (
                    <Loader2 size={16} className="animate-spin" />
                  ) : isSignUp ? (
                    'Create Account'
                  ) : (
                    'Sign In'
                  )}
                </Button>
              </div>
            </div>
          ) : (
            <>
              {/* Google Auth - Primary Option */}
              <div className="flex flex-col items-center space-y-4">
                <Button
                  type="button"
                  className="w-3/4 border border-gray-300 bg-white py-3 text-sm font-medium text-gray-900 shadow-sm hover:bg-gray-50"
                  disabled={loading || googleLoading}
                  onClick={handleGoogleAuth}
                >
                  <Icons.google />
                  {googleLoading ? <Loader2 size={16} className="animate-spin" /> : 'Continue with Google'}
                </Button>
                <p className="text-center text-xs text-gray-500">Recommended</p>
              </div>

              {/* Divider */}
              <div className="relative">
                <div className="absolute inset-0 flex items-center">
                  <span className="w-full border-t" />
                </div>
                <div className="relative flex justify-center text-xs uppercase">
                  <span className="bg-white px-2 text-gray-500">Or</span>
                </div>
              </div>

              {/* Email Option */}
              <div className="text-center">
                <Button
                  type="button"
                  variant="ghost"
                  className="h-auto px-4 py-2 text-sm font-normal text-gray-600 underline hover:text-gray-800"
                  disabled={loading || googleLoading}
                  onClick={() => setShowEmailOptions(true)}
                >
                  Continue with Email
                </Button>
              </div>
            </>
          )}

          {error && (
            <p className="text-center text-sm text-red-500">{error}</p>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
