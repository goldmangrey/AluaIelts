/** Server-side only: never accept release policy from request headers/body. */
export type ReviewProfile='LEGACY_COMPAT'|'SECURE_ENFORCED'|'SECURE_DEGRADED';
export function reviewProfile(env:{AI_REVIEW_PROFILE?:string}):ReviewProfile|'INVALID'{
 const value=env.AI_REVIEW_PROFILE??process.env.AI_REVIEW_PROFILE??'';
 return ['LEGACY_COMPAT','SECURE_ENFORCED','SECURE_DEGRADED'].includes(value)?value as ReviewProfile:'INVALID';
}
export function denyExplain(env:{AI_REVIEW_PROFILE?:string},module:'reading'|'listening'):Response|null{
 const profile=reviewProfile(env);
 if(profile==='LEGACY_COMPAT')return null;
 console.info('ai_review.direct_explain_denied',{module,outcome:profile==='INVALID'?'configuration':'retired'});
 return Response.json({error:{code:module==='reading'?'reading_ai_unavailable':'ai_review_unavailable'}},{status:profile==='INVALID'?503:410,headers:{'Cache-Control':'private, no-store',Vary:'Authorization','X-Content-Type-Options':'nosniff'}});
}
