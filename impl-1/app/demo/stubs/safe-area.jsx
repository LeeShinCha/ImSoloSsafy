import { View } from 'react-native';

export const SafeAreaProvider = ({ children }) => <View style={{ flex: 1 }}>{children}</View>;
export const SafeAreaView = View;
