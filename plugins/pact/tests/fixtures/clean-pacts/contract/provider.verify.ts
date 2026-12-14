// Provider verification shape (fixture text: never run).
export const options = {
  provider: 'users-api',
  providerBaseUrl: 'http://127.0.0.1:8000',
  publishVerificationResult: process.env.CI === 'true',
};
