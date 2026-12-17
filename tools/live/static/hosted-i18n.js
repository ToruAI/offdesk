// Texts of the hosted mode and of the audio buffer. app.js merges them into its I18N, so T() has
// them too; the sign-in page and the client list (pages.js) use them directly.
const mb = (n) => `${(n / 1e6).toFixed(1)} MB`;
export const HOSTED_I18N = {
  en: {
    signInTitle: 'Sign in', password: 'Password', signIn: 'Sign in', signOut: 'Sign out', clients: 'Clients',
    wrongPassword: 'Wrong password.', tooMany: (s) => `Too many attempts. Try again in ${s < 90 ? `${s} s` : `${Math.ceil(s / 60)} min`}.`,
    pickClient: 'Pick a client', noClients: 'No client folders yet. Create one on the server: offdesk init <clients folder>/<name>.',
    recNow: 'recording', loadFailed: 'Could not load the list. Refresh the page.',
    signedOutRec: 'You are signed out. The recording goes on and stays on this device. Sign in in a new tab, then come back here.',
    audioWaiting: (n) => `No connection. The audio stays on this device (${mb(n)}) and will be sent by itself.`,
    audioLater: (n) => `The end of the recording is still on this device (${mb(n)}). Keep this page open, or open it again later, and it will be sent.`,
    audioSent: 'All audio has reached the server.',
    audioRefused: (why) => `The server refused the audio (${why}). It stays on this device.`,
    audioPending: 'Sending audio left on this device…',
    signOutPending: 'There is unsent audio on this device. It will be sent after you sign in again. Sign out anyway?',
    noRecorder: 'This browser cannot record audio. Only the live transcript will be saved.',
    micEnded: 'The microphone stopped (a phone call or another app took it). Stop this recording and start a new one.',
  },
  pl: {
    signInTitle: 'Logowanie', password: 'Hasło', signIn: 'Zaloguj', signOut: 'Wyloguj', clients: 'Klienci',
    wrongPassword: 'Złe hasło.', tooMany: (s) => `Za dużo prób. Spróbuj za ${s < 90 ? `${s} s` : `${Math.ceil(s / 60)} min`}.`,
    pickClient: 'Wybierz klienta', noClients: 'Nie ma jeszcze folderów klientów. Załóż pierwszy na serwerze: offdesk init <folder klientów>/<nazwa>.',
    recNow: 'trwa nagranie', loadFailed: 'Nie udało się wczytać listy. Odśwież stronę.',
    signedOutRec: 'Wylogowano. Nagranie trwa i zostaje na tym urządzeniu. Zaloguj się w nowej karcie i wróć tutaj.',
    audioWaiting: (n) => `Brak połączenia. Dźwięk zostaje na tym urządzeniu (${mb(n)}) i wyśle się sam.`,
    audioLater: (n) => `Końcówka nagrania jest jeszcze na tym urządzeniu (${mb(n)}). Zostaw tę stronę otwartą albo otwórz ją później, a się wyśle.`,
    audioSent: 'Cały dźwięk dotarł na serwer.',
    audioRefused: (why) => `Serwer nie przyjął dźwięku (${why}). Zostaje na tym urządzeniu.`,
    audioPending: 'Wysyłam dźwięk, który został na tym urządzeniu…',
    signOutPending: 'Na tym urządzeniu jest niewysłany dźwięk. Wyśle się po ponownym zalogowaniu. Wylogować mimo to?',
    noRecorder: 'Ta przeglądarka nie umie nagrywać dźwięku. Zapisze się tylko transkrypcja na żywo.',
    micEnded: 'Mikrofon przestał działać (połączenie telefoniczne albo inna aplikacja). Zatrzymaj to nagranie i zacznij nowe.',
  },
};
