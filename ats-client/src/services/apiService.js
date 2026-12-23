import axios from 'axios';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

/** The API of the platform; the session is a cookie that scripts cannot read. */
const api = axios.create({ baseURL: API_URL, withCredentials: true });

let sessionEnded = () => {};

/** What to do when the server says the session is over. */
export const onSessionEnd = (callback) => {
  sessionEnded = callback;
};

api.interceptors.response.use(
  (response) => response,
  (error) => {
    // A 401 of the login form is a wrong password, not the end of a session.
    if (error.response?.status === 401 && error.config?.url !== '/token') sessionEnded();
    return Promise.reject(error);
  }
);

export default api;
