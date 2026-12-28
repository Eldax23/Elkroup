import { Link } from 'react-router';
import bulldog from '../../assets/pets/bulldog.webp';
import kitten from '../../assets/pets/kitten.webp';
import labrador from '../../assets/pets/labrador.webp';
import longhair from '../../assets/pets/longhair.webp';
import rabbit from '../../assets/pets/rabbit.webp';
import spaniel from '../../assets/pets/spaniel.webp';
import tabby from '../../assets/pets/tabby.webp';
import tuxedo from '../../assets/pets/tuxedo.webp';
import asleep from '../../assets/photos/tabby-asleep.webp';
import blanket from '../../assets/photos/tabby-blanket.webp';
import stretching from '../../assets/photos/tabby-stretching.webp';
import { Bone, Fish, Yarn } from '../../components/doodles';
import { Scallops } from '../../components/Scallops';
import { SitterSearch } from '../../components/SitterSearch';
import styles from './HomePage.module.css';

export function HomePage() {
  return (
    <>
      <title>Elkroup | Pet sitters in Egypt</title>
      <Hero />
      <section className={`on-dark ${styles.search}`}>
        <div className="container">
          <SitterSearch />
        </div>
      </section>
      <Kinds />
      <DailyPhotos />
      <CareSheet />
      <BecomeSitter />
    </>
  );
}

function Hero() {
  return (
    <section className={`sun ${styles.hero}`}>
      <Yarn className={styles.yarn} />
      <Bone className={styles.bone} />
      <Fish className={styles.fish} />
      <div className="container">
        <h1>Who’s watching the cat?</h1>
        <p>Or the dog. Or the rabbit. Find a sitter near you and get a photo every day until you are home.</p>
      </div>
      <div className={styles.crowd}>
        <img className={styles.labrador} src={labrador} alt="" />
        <img className={styles.longhair} src={longhair} alt="" />
        <img className={styles.tabby} src={tabby} alt="" />
        <img className={styles.bulldog} src={bulldog} alt="" />
        <img className={styles.rabbit} src={rabbit} alt="" />
      </div>
    </section>
  );
}

function Kinds() {
  return (
    <section className={`container ${styles.kinds}`}>
      <h2>Who needs looking after?</h2>
      <ul>
        <li>
          <Link to="/sitters?species=cat">
            <span className={`pink ${styles.tile}`}><img src={tuxedo} alt="" /></span>
            <h3>Cats</h3>
          </Link>
        </li>
        <li>
          <Link to="/sitters?species=dog">
            <span className={`sky ${styles.tile}`}><img src={bulldog} alt="" /></span>
            <h3>Dogs</h3>
          </Link>
        </li>
        <li>
          <Link to="/sitters?species=rabbit">
            <span className={`mint ${styles.tile}`}><img src={rabbit} alt="" /></span>
            <h3>Rabbits</h3>
          </Link>
        </li>
        <li>
          <Link to="/sitters">
            <span className={`sun ${styles.tile} ${styles.fishTile}`}><Fish /></span>
            <h3>Birds, fish and the rest</h3>
          </Link>
        </li>
      </ul>
    </section>
  );
}

function DailyPhotos() {
  return (
    <>
      <section className="sky">
        <div className={`container ${styles.photos}`}>
          <div>
            <h2>A photo a day, so you can stop worrying</h2>
            <ol>
              <li>
                <h3>Hand your pet over</h3>
                <p>You and the sitter both confirm it, and the stay begins.</p>
              </li>
              <li>
                <h3>Get your daily photo</h3>
                <p>If a day is missed, you will see that too.</p>
              </li>
              <li>
                <h3>Pick your pet up</h3>
                <p>You both confirm it. If something went wrong, report it and a person will look into it.</p>
              </li>
            </ol>
          </div>
          <div className={styles.prints}>
            <Print photo={blanket} alt="A tabby cat asleep on a checked blanket" text="Ate all his breakfast, then stole my blanket" day="Monday" />
            <Print photo={asleep} alt="A tabby cat asleep in white sheets" text="Hid until noon, came out for chicken" day="Friday" />
            <Print photo={stretching} alt="A tabby cat stretched out on a bed" text="He sleeps on my bed now" day="Sunday" />
          </div>
        </div>
      </section>
      <Scallops color="var(--sky)" />
    </>
  );
}

function Print({ photo, alt, text, day }: { photo: string; alt: string; text: string; day: string }) {
  return (
    <figure>
      <img src={photo} alt={alt} loading="lazy" />
      <figcaption>
        {text}
        <small>{day}</small>
      </figcaption>
    </figure>
  );
}

function CareSheet() {
  return (
    <section className={`container ${styles.care}`}>
      <div className={styles.sheet}>
        <img src={spaniel} alt="A brown spaniel resting his chin on a care sheet" width={696} height={359} loading="lazy" />
        <div className="pink">
          <h3>How to look after Biscuit</h3>
          <dl>
            <dt>Food</dt>
            <dd>Two cups a day. He will say he had none.</dd>
            <dt>Walks</dt>
            <dd>7 in the morning and after sunset</dd>
            <dt>Good to know</dt>
            <dd>Afraid of the vacuum, not of the sea</dd>
          </dl>
        </div>
      </div>
      <div className={styles.text}>
        <h2>You know the little things. Write them down once.</h2>
        <p>Your sitter can read the care sheet after accepting. When your pet is home, it closes again.</p>
        <Link className="button" to="/signup">Add your pet</Link>
      </div>
    </section>
  );
}

function BecomeSitter() {
  return (
    <section className={`mint ${styles.room}`}>
      <div className="container">
        <div className={styles.text}>
          <h2>Got room for one more?</h2>
          <p>Look after pets at your place. You choose which kinds, how many, and your price for a night. Owners pay you directly.</p>
          <Link className="button dark" to="/signup">Become a sitter</Link>
        </div>
      </div>
      <img src={kitten} alt="" loading="lazy" />
    </section>
  );
}
