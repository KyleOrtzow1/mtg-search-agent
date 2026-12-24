import { useCallback, useLayoutEffect, useRef } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { cardButtonId } from '../components/ResultsTable';

const PARAM = 'card';

/**
 * The card opened from a list of results. It lives in the address, so the
 * browser's Back button returns to the list, at the place the user left it.
 */
export function useOpenCard() {
	const [params, setParams] = useSearchParams();
	const navigate = useNavigate();
	const { state } = useLocation();
	const listScroll = useRef<number | null>(null);
	const lastOpenId = useRef<string | null>(null);
	const openId = params.get(PARAM);
	const cameFromList = state?.cameFromList === true;

	const openCard = useCallback(
		(id: string) => {
			listScroll.current = window.scrollY;
			setParams({ [PARAM]: id }, { state: { cameFromList: true } });
		},
		[setParams]
	);

	/** Moves from the open card to another one, without a step in the browser's history. */
	const showCard = useCallback(
		(id: string) => setParams({ [PARAM]: id }, { replace: true, state: { cameFromList } }),
		[setParams, cameFromList]
	);

	const closeCard = useCallback(() => {
		if (cameFromList) navigate(-1);
		else setParams({}, { replace: true });
	}, [cameFromList, navigate, setParams]);

	useLayoutEffect(() => {
		if (openId) {
			lastOpenId.current = openId;
			window.scrollTo(0, 0);
		} else if (lastOpenId.current) {
			if (listScroll.current !== null) window.scrollTo(0, listScroll.current);
			document.getElementById(cardButtonId(lastOpenId.current))?.focus();
			lastOpenId.current = null;
			listScroll.current = null;
		}
	}, [openId]);

	return { openId, openCard, showCard, closeCard };
}
