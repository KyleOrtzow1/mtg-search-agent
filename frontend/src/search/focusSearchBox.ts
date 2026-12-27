import { SEARCH_BOX_ID } from './constants';

/** Puts the cursor in the search box at the top of the page, with its text selected. */
export function focusSearchBox() {
	const box = document.getElementById(SEARCH_BOX_ID);
	if (!(box instanceof HTMLInputElement)) return;
	box.focus();
	box.select();
}
