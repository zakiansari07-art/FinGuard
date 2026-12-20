import {
  AuthenticationDetails,
  CognitoUser,
  CognitoUserAttribute,
  CognitoUserPool,
  CognitoUserSession,
} from "amazon-cognito-identity-js";

function pool(): CognitoUserPool {
  const userPoolId = process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID;
  const clientId = process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID;
  if (!userPoolId || !clientId) throw new Error("Cognito sign-in is not configured for this deployment.");
  return new CognitoUserPool({ UserPoolId: userPoolId, ClientId: clientId });
}

export function register(email: string, password: string): Promise<void> {
  return new Promise((resolve, reject) => {
    pool().signUp(email, password, [new CognitoUserAttribute({ Name: "email", Value: email })], [], (error) => {
      if (error) reject(error);
      else resolve();
    });
  });
}

export function confirmRegistration(email: string, code: string): Promise<void> {
  const user = new CognitoUser({ Username: email, Pool: pool() });
  return new Promise((resolve, reject) => {
    user.confirmRegistration(code, true, (error) => error ? reject(error) : resolve());
  });
}

export function authenticate(email: string, password: string, newPassword?: string): Promise<CognitoUserSession> {
  const user = new CognitoUser({ Username: email, Pool: pool() });
  return new Promise((resolve, reject) => {
    user.authenticateUser(new AuthenticationDetails({ Username: email, Password: password }), {
      onSuccess: resolve,
      onFailure: reject,
      newPasswordRequired: () => {
        if (!newPassword) reject(new Error("NEW_PASSWORD_REQUIRED"));
        else user.completeNewPasswordChallenge(newPassword, {}, {
          onSuccess: resolve,
          onFailure: reject,
        });
      },
    });
  });
}

export function currentAccessToken(): Promise<string | null> {
  const user = pool().getCurrentUser();
  if (!user) return Promise.resolve(null);
  return new Promise((resolve) => user.getSession((error: Error | null, session: CognitoUserSession | null) => {
    if (error || !session?.isValid()) resolve(null);
    else resolve(session.getAccessToken().getJwtToken());
  }));
}

export function signOutCognito(): void {
  pool().getCurrentUser()?.signOut();
}
