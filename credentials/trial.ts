/**
 * Length of the free trial every new Registrum key gets. Source of truth is the API:
 * GET https://api.registrum.co.uk/v1/plans -> signup_trial.days. Keep this in step with it.
 */
export const TRIAL_DAYS = 14;

/** The trial also ends at this many calls: signup_trial.total_calls. */
export const TRIAL_CALLS = 500;
