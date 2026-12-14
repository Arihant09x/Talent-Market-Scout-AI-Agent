import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Link } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";

const authSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
});

type AuthFormValues = z.infer<typeof authSchema>;

export function AuthPage() {
  const { login, register: registerAccount } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AuthFormValues>({
    resolver: zodResolver(authSchema),
  });

  const onSubmit = async (values: AuthFormValues) => {
    setServerError(null);
    try {
      if (mode === "login") {
        await login(values.email, values.password);
      } else {
        await registerAccount(values.email, values.password);
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Authentication failed. Check your credentials.";
      setServerError(message);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <Card className="w-full max-w-md">
        <CardHeader className="text-center">
          <img
            src="/assets/logo-mark.svg"
            alt="Talent Market Scout logo"
            className="mx-auto mb-3 h-10 w-10 rounded-lg"
          />
          <CardTitle>
            {mode === "login" ? "Sign in to Talent Market Scout" : "Create your account"}
          </CardTitle>
          <CardDescription>
            AI-powered talent intelligence for smarter hiring decisions.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Email
              </label>
              <Input type="email" placeholder="recruiter@company.com" {...register("email")} />
              {errors.email ? (
                <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>
              ) : null}
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Password
              </label>
              <Input type="password" placeholder="At least 8 characters" {...register("password")} />
              {errors.password ? (
                <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>
              ) : null}
            </div>

            {serverError ? (
              <p className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {serverError}
              </p>
            ) : null}

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
            </Button>
          </form>

          <div className="mt-4 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <Link to="/" className="hover:text-slate-800 dark:hover:text-slate-200">
              ← Back to overview
            </Link>
            <div>
              {mode === "login" ? "Need an account? " : "Already have an account? "}
              <button
                type="button"
                onClick={() => {
                  setServerError(null);
                  setMode(mode === "login" ? "register" : "login");
                }}
                className="font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
              >
                {mode === "login" ? "Register" : "Sign in"}
              </button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
