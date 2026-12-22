import './Auth.scss';

/** Sign-in pages: what ATS does on the left with a doodle, the form on the right. */
const AuthLayout = ({ doodle: Doodle, children }) => (
  <div className="auth">
    <div className="auth__panel">
      <div className="auth__story">
        {Doodle && <Doodle className="doodle auth__doodle" aria-hidden="true" />}
        <div>
          <h2 className="auth__headline">Your trading rules, run on schedule on a paper account</h2>
          <p className="auth__text">
            Write strategies from indicator rules or a trained model, test them on past prices, and
            let them trade virtual money at Alpaca until you trust them.
          </p>
        </div>
      </div>
      <div className="auth__form">{children}</div>
    </div>
  </div>
);

export default AuthLayout;
