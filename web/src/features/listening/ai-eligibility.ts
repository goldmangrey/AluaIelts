/** New inference is only available for incorrect and unanswered questions. */
export function canExplainListening(status:string):boolean {
 return status==='incorrect'||status==='unanswered';
}
