import { createContext, useContext } from 'react';
import type { AppContextType } from '../types';

const AppContext = createContext<AppContextType>(null!);
export const useApp = () => useContext(AppContext);
export { AppContext };
export type { AppContextType };
