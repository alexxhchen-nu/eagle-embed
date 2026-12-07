/** The part of Eagle's plugin API this plugin uses. */
interface EagleItemRef {
    id: string;
    name?: string;
    thumbnailURL?: string;
}

interface EagleApi {
    onPluginCreate(cb: (plugin: unknown) => void): void;
    onPluginShow(cb: () => void): void;
    onThemeChanged(cb: (theme: string) => void): void;
    app?: { theme?: string; locale?: string };
    item: {
        select(ids: string[]): Promise<unknown>;
        getByIds(ids: string[]): Promise<EagleItemRef[]>;
    };
    window: { setSize(width: number, height: number): Promise<unknown> };
    log: Record<"info" | "warn" | "error" | "debug", (message: string) => void>;
}

declare const eagle: EagleApi | undefined;
declare module "*?worker&inline" { const W: new () => Worker; export default W; }
