/** An on/off switch drawn like the Check button: a 2px accent outline, an accent knob when on. A plain button, so Glisse's switch is not restyled. */
interface Props {
    checked: boolean;
    onCheckedChange(next: boolean): void;
    "aria-label": string;
}

export function OutlineSwitch({ checked, onCheckedChange, ...rest }: Props) {
    return (
        <button
            type="button"
            role="switch"
            aria-checked={checked}
            aria-label={rest["aria-label"]}
            className="outline-switch"
            onClick={() => onCheckedChange(!checked)}
        >
            <span className="outline-switch-knob" />
        </button>
    );
}
