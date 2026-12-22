import api from './apiService';

/** The walk-forward report the advisor works from and its preset risk profiles. */
export const fetchAdvisorInfo = async () => (await api.get('/advisor')).data;

/** The recommendation for a risk profile (a preset, optionally changed). */
export const requestAdvice = async (profile) => (await api.post('/advisor', profile)).data;

/** The walk-forward evaluation behind the advice: results, tests and yearly choices. */
export const fetchEvidence = async () => (await api.get('/advisor/evidence')).data;
