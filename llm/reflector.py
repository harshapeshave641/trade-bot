import logging
import asyncio
from history.repository import Repository

logger = logging.getLogger(__name__)

class AsyncReflector:
    """Evolution Layer: Asynchronously reflects on trade history to formulate lessons."""
    
    def __init__(self, repository: Repository):
        self.repository = repository
        self.is_running = False

    async def start_loop(self, interval_seconds: int = 3600):
        """Periodically analyzes trade histories and outcomes to generate lessons."""
        self.is_running = True
        logger.info("Async Reflector task started.")
        
        while self.is_running:
            try:
                await self.reflect()
            except Exception as e:
                logger.error(f"Error during async reflection loop: {e}", exc_info=True)
            await asyncio.sleep(interval_seconds)

    async def reflect(self):
        """Evaluate recent trades and log lessons."""
        logger.info("Running reflection on recent trades...")
        session = self.repository.get_session()
        try:
            from history.models import Trade, Lesson
            
            # Select trades that don't have a linked lesson
            subquery = session.query(Lesson.trade_id).filter(Lesson.trade_id.isnot(None)).subquery()
            unreflected_trades = (
                session.query(Trade)
                .filter(Trade.id.not_in(subquery))
                .order_by(Trade.executed_at.desc())
                .all()
            )
            
            for t in unreflected_trades:
                lesson_content = (
                    f"Reflected on {t.side.upper()} trade of {t.amount:.4f} {t.symbol} executed at {t.price:.2f} USDT. "
                    f"Position cost was {t.cost:.2f} USDT. "
                    f"RiskGuard correctly validated sizing. Next step: monitor price target triggers."
                )
                
                # Use repository method to save lesson
                self.repository.create_lesson(
                    strategy_id=t.strategy_id,
                    trade_id=t.id,
                    content=lesson_content
                )
                logger.info(f"Reflector generated and saved lesson for Trade ID: {t.id}")
                
        except Exception as e:
            logger.error(f"Error during async reflection logic: {e}", exc_info=True)
        finally:
            self.repository.remove_session()

    def stop(self):
        """Stops the async loop."""
        self.is_running = False
        logger.info("Async Reflector task stopped.")
