import { useEffect } from 'react';
import { useLocation, useNavigationType } from 'react-router';

// a new page starts from the top , but going back returns to where the user was
export function ScrollToTop() {
  const { pathname } = useLocation();
  const navigationType = useNavigationType();

  useEffect(() => {
    // not returned , because some browsers return a promise and react would treat it as the cleanup
    if (navigationType !== 'POP') window.scrollTo(0, 0);
  }, [pathname, navigationType]);

  return null;
}
