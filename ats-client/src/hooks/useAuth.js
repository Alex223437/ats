import { useCallback } from 'react';
import useApiRequest from './useApiRequest';

/** Signing up and logging in; the context keeps who is logged in. */
export const useAuth = () => {
  const { request, loading } = useApiRequest(false);

  const registerUser = useCallback(
    (data) => request({ url: '/register', method: 'POST', data }),
    [request]
  );

  const loginUser = useCallback(
    (login, password) =>
      request({
        url: '/token',
        method: 'POST',
        data: new URLSearchParams({ username: login, password }),
      }),
    [request]
  );

  return { registerUser, loginUser, loading };
};
