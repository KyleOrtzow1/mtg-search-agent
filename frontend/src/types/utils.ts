// Hand-maintained — cannot be auto-generated from Pydantic.

// PaginatedResponse<T> is excluded from generation because Pydantic's generic
// model PaginatedResponse[T] cannot be expressed in a static JSON Schema.
export interface PaginatedResponse<T> {
	items: T[];
	total: number;
	limit: number;
	offset: number;
}

// ColorFilterMode is inlined into FilterState by the generator as a string
// literal union. Re-exported here as a named type so callers can use it as a
// standalone annotation without indexing into FilterState.
export type ColorFilterMode = 'identity' | 'color';
