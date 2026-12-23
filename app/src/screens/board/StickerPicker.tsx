import { useState } from 'react';
import { Image, Keyboard, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { color, s } from '../../community/ui/kit';
import { readSticker, stickers, type Sticker } from './stickers';

export function BoardBody({ body }: { body?: string | null }) {
  if (!body) return null;
  const { text, sticker } = readSticker(body);
  return (
    <>
      {text ? <Text style={s.body}>{text}</Text> : null}
      {sticker ? <Image accessibilityLabel={`멍냥콘 ${sticker.name}`} source={sticker.source} style={styles.sent} /> : null}
    </>
  );
}

type PickerProps = {
  selected?: Sticker;
  onChange: (value?: Sticker) => void;
  disabled: boolean;
};

export function StickerPicker({ selected, onChange, disabled }: PickerProps) {
  const [open, setOpen] = useState(false);
  const { width } = useWindowDimensions();
  const choose = (sticker?: Sticker) => {
    onChange(sticker);
    setOpen(false);
  };
  return (
    <View style={styles.picker}>
      <View style={s.row}>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }}
          disabled={disabled} style={[styles.toggle, open && styles.active]}
          onPress={() => { Keyboard.dismiss(); setOpen(!open); }}>
          <Image source={stickers[0].source} style={styles.icon} />
          <Text style={s.label}>{open ? '닫기' : selected ? '멍냥콘 바꾸기' : '멍냥콘'}</Text>
        </Pressable>
        {selected && !open ? (
          <Pressable accessibilityRole="button" accessibilityLabel="멍냥콘 빼기" disabled={disabled}
            onPress={() => choose()} style={s.row}>
            <Image source={selected.source} accessibilityLabel={selected.name} style={styles.preview} />
            <Text style={s.sub}>빼기</Text>
          </Pressable>
        ) : null}
      </View>
      {open ? (
        <View style={styles.grid}>
          {stickers.map(item => (
            <Pressable key={item.name} accessibilityRole="button" accessibilityLabel={`멍냥콘 ${item.name}`}
              accessibilityState={{ selected: item === selected }} disabled={disabled}
              style={({ pressed }) => [styles.cell, width >= 620 && styles.wide, (pressed || item === selected) && styles.active]}
              onPress={() => choose(item)}>
              <Image source={item.source} style={styles.option} resizeMode="contain" />
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  picker: { gap: 8 },
  toggle: {
    flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12,
    minHeight: 44, backgroundColor: color.wash, borderRadius: 16,
  },
  icon: { width: 30, height: 30, borderRadius: 8 },
  preview: { width: 70, height: 70, borderRadius: 14 },
  sent: { width: 132, height: 132, borderRadius: 18 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', backgroundColor: color.wash, padding: 6, borderRadius: 18 },
  cell: { width: '25%', padding: 4, alignItems: 'center', borderRadius: 14 },
  wide: { width: '12.5%' },
  option: { width: '100%', maxWidth: 70, aspectRatio: 1, borderRadius: 10 },
  active: { backgroundColor: color.petal },
});
